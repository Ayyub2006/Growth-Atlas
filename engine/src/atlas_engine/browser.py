"""Headless-Chromium rendering as an httpx transport, for sites whose listings exist only after JavaScript runs.

It renders exactly what a visitor's browser would, with the engine's honest user agent: no stealth plugins, no fingerprint
spoofing, no challenge solving. A block or challenge page comes back as an ordinary response and the fetcher stops on it.

Chromium follows redirect hops without telling route handlers, so the gate below fetches every request itself with redirects
off and checks each hop. The main page may never leave the source's hosts: its redirects are handed back to the fetcher, which
applies its own host and scope rules. Subresources may never reach a loopback, private or link-local address.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit

import httpx

RENDER_TIMEOUT_MS = 45_000
SETTLE_MS = 2_000  # late client-side rendering after the network goes idle
MAX_SUBRESOURCE_HOPS = 3
DNS_VERDICT_SECONDS = 30.0
SKIPPED_RESOURCES = frozenset(
    {"image", "media", "font"}
)  # never loaded: faster, and nothing to read
INTERNAL_SUFFIXES = (".local", ".internal", ".localdomain", ".lan", ".home.arpa")


NAT64 = ipaddress.ip_network("64:ff9b::/96")
SIX_TO_FOUR = ipaddress.ip_network("2002::/16")
IPV4_COMPATIBLE = ipaddress.ip_network("::/96")


def _embedded_ipv4(address: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped
    if address in NAT64:
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    if address in IPV4_COMPATIBLE:  # ::a.b.c.d (deprecated) still routes to a.b.c.d on some stacks
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    if address in SIX_TO_FOUR:
        return ipaddress.IPv4Address((int(address) >> 80) & 0xFFFFFFFF)
    return None


def _is_internal_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Fail closed: anything that is not a plain global unicast address is internal (CGNAT, multicast, benchmarking, ULA, ...),
    and IPv4 addresses embedded in IPv6 (mapped, NAT64, 6to4) are judged by the IPv4 address inside."""
    if (
        isinstance(address, ipaddress.IPv6Address)
        and (inner := _embedded_ipv4(address)) is not None
    ):
        return _is_internal_address(inner)
    return (
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or address.is_loopback
        or address.is_private
        or address.is_link_local
    )


def is_internal_host(host: str) -> bool:
    """Loopback, private, link-local and internal-looking names, including the legacy IPv4 forms browsers accept
    (decimal 2130706433, hex 0x7f000001, octal 0177.0.0.1, short 127.1)."""
    name = host.strip("[]").lower()
    if name == "localhost" or name.endswith(INTERNAL_SUFFIXES):
        return True
    try:
        return _is_internal_address(ipaddress.ip_address(name))
    except ValueError:
        pass
    try:
        return _is_internal_address(
            ipaddress.IPv4Address(socket.inet_aton(name))
        )  # legacy numeric forms
    except (OSError, ValueError):
        return False


async def _system_resolver(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


async def resolves_internal(host: str, resolver=_system_resolver) -> bool:
    """True when the name resolves to ANY internal address, or does not resolve at all (refuse rather than guess)."""
    try:
        addresses = await resolver(host)
    except OSError:
        return True
    return not addresses or any(
        _is_internal_address(ipaddress.ip_address(a.split("%")[0])) for a in addresses
    )


class BrowserTransport(httpx.AsyncBaseTransport):
    def __init__(
        self,
        *,
        user_agent: str,
        proxy: str | None,
        allowed_hosts: tuple[str, ...] = (),
        resolver=None,
        clock=time.monotonic,
    ):
        self._resolver = resolver or _system_resolver
        self._clock = clock
        self._allowed = frozenset(h.lower() for h in allowed_hosts)
        self._user_agent = user_agent
        self._proxy = proxy
        self._lock = asyncio.Lock()  # one page at a time: the engine paces requests anyway
        self._redirect: tuple[int, str] | None = None
        self._resolved: dict[str, tuple[float, bool]] = {}  # host -> (checked at, internal?)
        self.blocks_websockets = (
            True  # rendered pages may not open WebSockets: the gate only sees HTTP
        )
        self._playwright = None
        self._browser = None
        self._context = None

    async def _ensure(self) -> None:
        if self._context is not None:
            return
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        options = {"proxy": {"server": self._proxy}} if self._proxy else {}
        self._browser = await self._playwright.chromium.launch(**options)
        self._context = await self._browser.new_context(
            user_agent=self._user_agent, service_workers="block", **options
        )
        await self._context.route("**/*", self._gate)
        await self._context.route_web_socket("**/*", lambda ws: ws.close())

    async def _blocked(self, host: str, *, main: bool) -> bool:
        if main and self._allowed and host not in self._allowed:
            return True
        if host in self._allowed:
            return False  # the source's own hosts were approved by name; the VPN or the network decides reachability
        if is_internal_host(host):
            return True
        checked = self._resolved.get(host)
        if checked is None or self._clock() - checked[0] > DNS_VERDICT_SECONDS:
            # a public-looking name must not map to an internal address; verdicts expire so a rebinding name is caught on a later check
            checked = (self._clock(), await resolves_internal(host, self._resolver))
            self._resolved[host] = checked
        return checked[1]

    async def _gate(self, route) -> None:
        request = route.request
        if request.resource_type in SKIPPED_RESOURCES:
            await route.abort("blockedbyclient")
            return
        main = request.is_navigation_request() and request.frame.parent_frame is None
        url = request.url
        for _ in range(MAX_SUBRESOURCE_HOPS + 1):
            if await self._blocked((urlsplit(url).hostname or "").lower(), main=main):
                await route.abort("blockedbyclient")
                return
            try:
                response = await route.fetch(url=url, max_redirects=0, timeout=RENDER_TIMEOUT_MS)
            except Exception:  # noqa: BLE001 - any fetch failure is a failed request for the page
                await route.abort("failed")
                return
            location = response.headers.get("location")
            if not (300 <= response.status < 400 and location):
                await route.fulfill(response=response)
                return
            target = urljoin(url, location)
            if main:
                self._redirect = (
                    response.status,
                    target,
                )  # the fetcher decides whether to follow it
                await route.abort("aborted")
                return
            url = target
        await route.abort("failed")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            raise httpx.UnsupportedProtocol("the browser transport only renders GET pages")
        async with self._lock:
            await self._ensure()
            self._redirect = None
            page = await self._context.new_page()
            try:
                response = await page.goto(
                    str(request.url), wait_until="networkidle", timeout=RENDER_TIMEOUT_MS
                )
                await page.wait_for_timeout(SETTLE_MS)
                if (
                    self._allowed
                    and (urlsplit(page.url).hostname or "").lower() not in self._allowed
                ):
                    raise httpx.ConnectError("browser ended on a host outside the source's hosts")
                html = (await page.content()).encode("utf-8")
                status = response.status if response else 200
            except Exception as exc:
                if self._redirect:
                    status, target = self._redirect
                    return httpx.Response(status, headers={"location": target}, request=request)
                raise httpx.ConnectError(f"browser render failed: {type(exc).__name__}") from exc
            finally:
                await page.close()
        return httpx.Response(
            status,
            headers={"content-type": "text/html; charset=utf-8"},
            content=html,
            request=request,
        )

    async def aclose(self) -> None:
        if self._context is not None:
            await self._context.close()
            await self._browser.close()
            await self._playwright.stop()
            self._context = self._browser = self._playwright = None
