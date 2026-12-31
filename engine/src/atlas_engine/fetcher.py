"""One polite fetch. Order: allow-list, access gate, robots, breaker, rate limiter.

The fetcher never evades anything: a block, challenge or captcha is classified, counted
against the breaker, and reported. It does not retry around it.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import httpx

from atlas_engine.blocks import classify
from atlas_engine.breaker import DEFAULT_THRESHOLD, Breaker
from atlas_engine.config import SourceConfig, url_in_scope
from atlas_engine.gate import AccessGate, Mode
from atlas_engine.ratelimit import HostLimiter, Outcome, parse_retry_after
from atlas_engine.robots import RobotsCache
from atlas_engine.snapshots import ExtractFailed, SnapshotRef, SnapshotStore, UnsupportedContent
from atlas_engine.urls import canonicalize

MAX_REDIRECTS = 5
PROBE_MAX_REDIRECTS = 1
MAX_BYTES = 10 * 1024 * 1024
MAX_PDF_BYTES = 50 * 1024 * 1024
HEAD_BYTES = 8192
PROBE_FLOOR_SECONDS = 10.0
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class Timings:
    wait_ms: float = 0.0
    ttfb_ms: float = 0.0
    total_ms: float = 0.0
    bytes: int = 0


@dataclass(frozen=True)
class FetchResult:
    kind: str
    status: int | None
    snapshot: SnapshotRef | None
    timings: Timings
    reason: str
    final_url: str | None = None


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class _Body:
    head: bytes
    data: bytes
    too_large: bool


class Fetcher:
    def __init__(
        self,
        *,
        gate: AccessGate,
        robots: RobotsCache,
        breaker: Breaker,
        limiter: HostLimiter,
        snapshots: SnapshotStore,
        client: httpx.AsyncClient,
        user_agent: str,
        proxy_client: httpx.AsyncClient | None = None,
        proxy_robots: RobotsCache | None = None,
        browser_client: httpx.AsyncClient | None = None,
        clock: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self._gate = gate
        self._robots = robots
        self._breaker = breaker
        self._limiter = limiter
        self._snapshots = snapshots
        self._client = client
        self._proxy_client = proxy_client
        self._proxy_robots = proxy_robots
        self._browser_client = browser_client
        self._user_agent = user_agent
        self._clock = clock
        self._mono = monotonic

    def _result(self, kind, reason, *, status=None, snapshot=None, timings=None, final_url=None):
        return FetchResult(kind, status, snapshot, timings or Timings(), reason, final_url)

    async def fetch(
        self, src: SourceConfig, url: str, stop: asyncio.Event | None = None
    ) -> FetchResult:
        try:
            current = canonicalize(url)
        except ValueError as exc:
            return self._result("other", f"invalid url: {exc}")
        if src.render == "browser" and self._browser_client is None:
            return self._result(
                "browser_unavailable", "source needs the headless browser and none is configured"
            )
        if src.network == "vpn" and (self._proxy_client is None or self._proxy_robots is None):
            return self._result(
                "vpn_unavailable", "source requires the VPN proxy and none is configured"
            )
        if urlsplit(current).hostname not in src.hosts:
            return self._result("gate_denied", "host not in source allow-list")
        decision = await self._gate.reserve(src)
        if not decision.allowed:
            return self._result("gate_denied", decision.reason)
        return await self._follow(src, current, decision.mode, stop)

    async def _follow(
        self, src: SourceConfig, url: str, mode: Mode, stop: asyncio.Event | None
    ) -> FetchResult:
        started = self._mono()
        limit = PROBE_MAX_REDIRECTS if mode is Mode.PROBE else MAX_REDIRECTS
        for hop in range(limit + 1):
            result, location = await self._hop(src, url, mode, started, first=hop == 0, stop=stop)
            if location is None:
                return result
            target = self._redirect_target(src, url, location)
            if target is None:
                return self._result("redirect_refused", "redirect to a host outside the allow-list")
            url = target
        reason = (
            "probe mode follows at most one redirect"
            if mode is Mode.PROBE
            else "too many redirects"
        )
        return self._result("redirect_refused", reason, final_url=url)

    @staticmethod
    def _redirect_target(src: SourceConfig, url: str, location: str) -> str | None:
        try:
            target = canonicalize(urljoin(url, location))
        except ValueError:
            return None
        in_hosts = urlsplit(target).hostname in src.hosts
        return target if in_hosts and url_in_scope(src, target) else None

    async def _acquire(self, host: str, stop: asyncio.Event | None):
        """Wait for the rate limiter, but give up promptly when a stop is requested."""
        if stop is None:
            return await self._limiter.acquire(host)
        acquiring = asyncio.create_task(self._limiter.acquire(host))
        stopping = asyncio.create_task(stop.wait())
        await asyncio.wait({acquiring, stopping}, return_when=asyncio.FIRST_COMPLETED)
        stopping.cancel()
        if acquiring.done() and not acquiring.cancelled():
            return acquiring.result()
        acquiring.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await acquiring
        return None

    async def _hop(self, src, url, mode, started, *, first, stop=None):
        host = urlsplit(url).hostname
        robots = self._proxy_robots if src.network == "vpn" else self._robots
        verdict = await robots.can_fetch(url)
        if not verdict.allowed and not src.ignore_robots:
            kind = "robots_unavailable" if verdict.retry_later else "robots_denied"
            return self._result(kind, verdict.reason, final_url=url), None
        if verdict.crawl_delay:
            self._limiter.raise_floor(host, verdict.crawl_delay)
        if mode is Mode.PROBE:
            self._limiter.raise_floor(host, PROBE_FLOOR_SECONDS)
        if not await self._breaker.allow(host):
            return self._result("breaker_open", "circuit breaker is open", final_url=url), None
        headers = {"User-Agent": self._user_agent}
        if first and mode is Mode.FULL:
            headers |= await self._snapshots.latest_validators(src.id, url)
        waited = self._mono()
        slot = await self._acquire(host, stop)
        if slot is None:
            return self._result("stopped", "stop requested while waiting", final_url=url), None
        wait_ms = (self._mono() - waited) * 1000
        sent = self._mono()
        outcome = Outcome(None, None, 0.0)
        try:
            outcome, result, location = await self._request(src, url, mode, headers, wait_ms, sent)
        except httpx.HTTPError as exc:
            outcome = Outcome(None, None, self._mono() - sent)
            result = self._result("error", type(exc).__name__, final_url=url)
            location = None
        finally:
            slot.release(outcome)
        return result, location

    async def _request(self, src, url, mode, headers, wait_ms, sent):
        if src.render == "browser":
            client = self._browser_client
        else:
            client = self._proxy_client if src.network == "vpn" else self._client
        async with client.stream("GET", url, headers=headers, follow_redirects=False) as r:
            ttfb_ms = (self._mono() - sent) * 1000
            if r.status_code in REDIRECT_STATUSES and r.headers.get("location"):
                outcome = Outcome(r.status_code, None, self._mono() - sent)
                return outcome, None, r.headers["location"]
            body = await self._read(r)
            elapsed = self._mono() - sent
            timings = Timings(wait_ms, ttfb_ms, elapsed * 1000, len(body.data))
            lowered = {k.lower(): v for k, v in r.headers.items()}
            kind = classify(r.status_code, lowered, body.head)
            retry_after = parse_retry_after(lowered.get("retry-after"), self._clock())
            outcome = Outcome(r.status_code, retry_after, elapsed)
            if body.too_large:
                result = self._result(
                    "too_large",
                    "body exceeds size cap",
                    status=r.status_code,
                    timings=timings,
                    final_url=url,
                )
                return outcome, result, None
            await self._breaker.record(
                urlsplit(url).hostname,
                kind,
                threshold=1 if mode is Mode.PROBE else DEFAULT_THRESHOLD,
            )
            if kind == "blocked" and mode is Mode.PROBE:
                await self._gate.mark_blocked(src.id, f"blocked in probe at {urlsplit(url).netloc}")
            result = await self._finish(src, url, mode, r, lowered, body, kind, timings)
            return outcome, result, None

    async def _finish(self, src, url, mode, response, headers, body, kind, timings):
        if kind != "ok":
            return self._result(
                kind,
                f"http {response.status_code}",
                status=response.status_code,
                timings=timings,
                final_url=url,
            )
        try:
            ref = await self._snapshots.write(
                source_id=src.id,
                url=url,
                status=response.status_code,
                headers=headers,
                body=body.data,
                fetched_at=self._clock(),
                timings={
                    "wait_ms": timings.wait_ms,
                    "ttfb_ms": timings.ttfb_ms,
                    "total_ms": timings.total_ms,
                    "bytes": timings.bytes,
                },
                evidence_only=mode is Mode.PROBE,
            )
        except UnsupportedContent as exc:
            return self._result(
                "other", str(exc), status=response.status_code, timings=timings, final_url=url
            )
        except ExtractFailed as exc:
            return self._result(
                "extract_failed",
                str(exc),
                status=response.status_code,
                timings=timings,
                final_url=url,
            )
        return self._result(
            "ok",
            "stored",
            status=response.status_code,
            snapshot=ref,
            timings=timings,
            final_url=url,
        )

    async def _read(self, response: httpx.Response) -> _Body:
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        cap = MAX_PDF_BYTES if mime == "application/pdf" else MAX_BYTES
        declared = response.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > cap:
            return _Body(b"", b"", True)
        keep_all = 200 <= response.status_code < 300
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            chunks.append(chunk)
            total += len(chunk)
            if total > cap:
                return _Body(b"", b"", True)
            if not keep_all and total >= HEAD_BYTES:
                break
        data = b"".join(chunks)
        return _Body(data[:HEAD_BYTES], data if keep_all else b"", False)
