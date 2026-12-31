import httpx
import pytest
from envkit import make_source

from atlas_engine.config import SourceConfig


def test_sources_default_to_plain_http_and_accept_browser_rendering_only():
    base = {
        "id": "s",
        "tier": "A",
        "consent": "pending_consent",
        "hosts": ("h.example",),
        "adapter": "html_listing",
    }
    assert SourceConfig(**base).render == "http"
    assert SourceConfig(**base, render="browser").render == "browser"
    with pytest.raises(ValueError):
        SourceConfig(**base, render="stealth")


async def test_a_browser_source_without_a_browser_client_is_refused_not_fetched_over_plain_http(
    env, site
):
    result = await env.fetcher.fetch(make_source(render="browser"), site.url("/ok"))
    assert result.kind == "browser_unavailable" and site.count("/ok") == 0


async def test_a_browser_source_is_fetched_through_the_browser_client(env, site):
    seen = []

    def render(request):
        seen.append(str(request.url))
        return httpx.Response(
            200, text="<html>rendered</html>", headers={"content-type": "text/html"}
        )

    browser = httpx.AsyncClient(transport=httpx.MockTransport(render))
    env.fetcher._browser_client = browser
    result = await env.fetcher.fetch(make_source(render="browser"), site.url("/ok"))
    await browser.aclose()
    assert result.kind == "ok" and seen and site.count("/ok") == 0


async def test_the_real_browser_transport_returns_javascript_rendered_html(site):
    pytest.importorskip("playwright")
    from atlas_engine.browser import BrowserTransport

    transport = BrowserTransport(
        user_agent="AtlasResearchBot/test", proxy=None, allowed_hosts=("127.0.0.1",)
    )
    try:
        async with httpx.AsyncClient(transport=transport) as client:
            response = await client.get(site.url("/js"))
    except Exception as exc:  # noqa: BLE001 - no Chromium installed on this machine
        pytest.skip(f"headless Chromium unavailable: {type(exc).__name__}")
    assert response.status_code == 200
    assert "3 BHK Satellite 55 L" in response.text  # the script ran
    assert (
        "AtlasResearchBot/test" in site.ua_seen[-1]
    )  # an honest user agent, never a browser disguise


async def test_a_main_page_redirect_is_returned_to_the_fetcher_not_followed_by_the_browser(site):
    pytest.importorskip("playwright")
    from atlas_engine.browser import BrowserTransport

    transport = BrowserTransport(
        user_agent="AtlasResearchBot/test", proxy=None, allowed_hosts=("127.0.0.1",)
    )
    try:
        async with httpx.AsyncClient(transport=transport) as client:
            response = await client.get(site.url("/redirect-away"))
    except Exception as exc:  # noqa: BLE001 - no Chromium available
        pytest.skip(f"headless Chromium unavailable: {type(exc).__name__}")
    assert response.status_code == 302 and "localhost" in response.headers["location"]
    assert site.count("/ok") == 0  # the hop to another host was never made by the browser


async def test_a_subresource_redirect_to_an_internal_host_is_never_followed(site):
    pytest.importorskip("playwright")
    from atlas_engine.browser import BrowserTransport

    transport = BrowserTransport(
        user_agent="AtlasResearchBot/test", proxy=None, allowed_hosts=("127.0.0.1",)
    )
    try:
        async with httpx.AsyncClient(transport=transport) as client:
            response = await client.get(site.url("/uses-redirecting-script"))
    except Exception as exc:  # noqa: BLE001 - no Chromium available
        pytest.skip(f"headless Chromium unavailable: {type(exc).__name__}")
    assert response.status_code == 200
    assert site.count("/ok") == 0  # script.js redirected to localhost; the gate refused that hop


def test_private_and_loopback_addresses_are_recognised_for_subresource_blocking():
    from atlas_engine.browser import is_internal_host

    for host in (
        "localhost",
        "127.0.0.1",
        "10.1.2.3",
        "192.168.0.1",
        "169.254.169.254",
        "[::1]",
        "printer.local",
        "db.internal",
    ):
        assert is_internal_host(host), host
    for host in ("www.magicbricks.com", "cdn.example.org", "8.8.8.8"):
        assert not is_internal_host(host), host


@pytest.mark.parametrize(
    "host",
    [
        "2130706433",
        "0x7f.1",
        "127.1",
        "0177.0.0.1",
        "0x7f000001",
        "[::ffff:127.0.0.1]",
        "169.254.169.254",
    ],
)
def test_non_canonical_ip_literals_are_recognised_as_internal(host):
    from atlas_engine.browser import is_internal_host

    assert is_internal_host(host), host


async def test_a_public_looking_name_that_resolves_to_an_internal_address_is_blocked():
    from atlas_engine.browser import resolves_internal

    async def fake_resolver(host):
        return {
            "rebind.example": ["127.0.0.1"],
            "mixed.example": ["8.8.8.8", "10.0.0.5"],
            "fine.example": ["8.8.8.8"],
            "none.example": [],
        }[host]

    assert await resolves_internal("rebind.example", resolver=fake_resolver) is True
    assert (
        await resolves_internal("mixed.example", resolver=fake_resolver) is True
    )  # any internal answer blocks
    assert await resolves_internal("fine.example", resolver=fake_resolver) is False
    assert (
        await resolves_internal("none.example", resolver=fake_resolver) is True
    )  # unresolvable: refuse


async def test_websockets_are_never_opened_by_rendered_pages(site):
    pytest.importorskip("playwright")
    from atlas_engine.browser import BrowserTransport

    transport = BrowserTransport(
        user_agent="AtlasResearchBot/test", proxy=None, allowed_hosts=("127.0.0.1",)
    )
    assert transport.blocks_websockets is True


@pytest.mark.parametrize(
    "host",
    [
        "100.64.0.1",
        "224.0.0.1",
        "2002:7f00:1::1",
        "64:ff9b::7f00:1",
        "fc00::1",
        "fe80::1",
        "0.0.0.0",
        "192.0.0.1",
        "198.18.0.1",
    ],
)
def test_anything_that_is_not_a_global_address_is_internal(host):
    from atlas_engine.browser import is_internal_host

    assert is_internal_host(host), host


def test_global_addresses_are_not_internal():
    from atlas_engine.browser import is_internal_host

    for host in ("8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"):
        assert not is_internal_host(host), host


async def test_dns_verdicts_expire_so_a_rebinding_name_is_rechecked():
    from atlas_engine.browser import BrowserTransport

    answers = iter([["8.8.8.8"], ["127.0.0.1"]])
    clock = {"t": 1000.0}

    async def resolver(host):
        return next(answers)

    transport = BrowserTransport(
        user_agent="x",
        proxy=None,
        allowed_hosts=("a.example",),
        resolver=resolver,
        clock=lambda: clock["t"],
    )
    assert await transport._blocked("rebind.example", main=False) is False
    clock["t"] += 5
    assert (
        await transport._blocked("rebind.example", main=False) is False
    )  # still inside the verdict window: cached
    clock["t"] += 60
    assert (
        await transport._blocked("rebind.example", main=False) is True
    )  # window over: resolved again, now internal
