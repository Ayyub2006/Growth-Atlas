import httpx
import pytest
from envkit import make_source

from atlas_engine.config import SourceConfig
from atlas_engine.vpn import exit_country, vpn_exit_is_india, vpn_exit_is_us


def test_sources_default_to_direct_and_accept_vpn_but_nothing_else():
    base = {
        "id": "s",
        "tier": "A",
        "consent": "pending_consent",
        "hosts": ("h.example",),
        "adapter": "sitemap",
    }
    assert SourceConfig(**base).network == "direct"
    assert SourceConfig(**base, network="vpn").network == "vpn"
    with pytest.raises(ValueError):
        SourceConfig(**base, network="tor")


def test_sources_default_to_the_us_exit_policy_unless_opted_into_not_india():
    base = {
        "id": "s",
        "tier": "A",
        "consent": "pending_consent",
        "hosts": ("h.example",),
        "adapter": "sitemap",
        "network": "vpn",
    }
    assert SourceConfig(**base).vpn_exit == "us"
    assert SourceConfig(**base, vpn_exit="not_india").vpn_exit == "not_india"
    with pytest.raises(ValueError):
        SourceConfig(**base, vpn_exit="not_us")


@pytest.mark.parametrize(
    ("body", "ok"),
    [
        ("United States\n", True),
        ("US", True),
        ("USA", True),
        ("India\n", False),
        ("", False),
        ("<html>blocked</html>", False),
    ],
)
def test_only_a_us_exit_counts(body, ok):
    assert vpn_exit_is_us(body) is ok


@pytest.mark.parametrize(
    ("body", "ok"),
    [
        ("India\n", True),
        ("IN", True),
        ("Germany\n", False),
        ("United States", False),
        ("", False),
        ("<html>blocked</html>", False),
    ],
)
def test_only_an_india_exit_counts_as_india(body, ok):
    assert vpn_exit_is_india(body) is ok


@pytest.mark.asyncio
async def test_exit_country_reads_the_plain_text_answer_and_swallows_network_errors():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="United States\n"))
    ) as good:
        assert await exit_country(good) == "United States"

    def boom(request):
        raise httpx.ConnectError("proxy down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(boom)) as dead:
        assert await exit_country(dead) is None


async def test_a_vpn_source_without_a_proxy_is_never_fetched_directly(env, site):
    result = await env.fetcher.fetch(make_source(network="vpn"), site.url("/ok"))
    assert result.kind == "vpn_unavailable" and site.count("/ok") == 0


async def test_a_vpn_source_goes_through_the_proxy_client_not_the_direct_one(env, site):
    seen = []

    def via_proxy(request):
        seen.append(str(request.url))
        return httpx.Response(200, text="<html>ok</html>", headers={"content-type": "text/html"})

    proxy = httpx.AsyncClient(transport=httpx.MockTransport(via_proxy))
    env.fetcher._proxy_client = proxy
    env.fetcher._proxy_robots = env.fetcher._robots  # robots path is exercised elsewhere
    result = await env.fetcher.fetch(
        make_source(network="vpn", ignore_robots=True), site.url("/ok")
    )
    await proxy.aclose()
    assert result.kind == "ok" and seen and site.count("/ok") == 0


def _answer(country_by_host):
    def handler(request):
        return httpx.Response(200, text=country_by_host[request.url.host])

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


HOSTS = ("ifconfig.co", "ipinfo.io", "api.country.is")


@pytest.mark.asyncio
async def test_the_us_policy_still_requires_a_us_exit_by_default():
    from atlas_engine.vpn import vpn_ready

    split_us = await vpn_ready(
        _answer(
            dict(
                zip(
                    HOSTS, ("The Netherlands", "US", '{"ip":"1.2.3.4","country":"US"}'), strict=True
                )
            )
        )
    )
    unanimous_non_us = await vpn_ready(
        _answer(dict(zip(HOSTS, ("Netherlands", "NL", '{"country":"NL"}'), strict=True)))
    )
    assert split_us is True  # default required="us"
    assert unanimous_non_us is False


@pytest.mark.asyncio
async def test_the_not_india_policy_is_ready_once_most_geolocation_services_agree_it_is_not_india():
    from atlas_engine.vpn import vpn_ready

    non_us_but_not_india = await vpn_ready(
        _answer(
            dict(
                zip(
                    HOSTS, ("The Netherlands", "US", '{"ip":"1.2.3.4","country":"US"}'), strict=True
                )
            )
        ),
        "not_india",
    )
    unanimous_india = await vpn_ready(
        _answer(dict(zip(HOSTS, ("India", "IN", '{"country":"IN"}'), strict=True))), "not_india"
    )
    split_india = await vpn_ready(
        _answer(dict(zip(HOSTS, ("India", "Germany", '{"country":"DE"}'), strict=True))),
        "not_india",
    )
    assert non_us_but_not_india is True
    assert unanimous_india is False
    assert split_india is True  # 2 of 3 services say it isn't India; that's enough to pass


@pytest.mark.asyncio
async def test_an_unrecognised_answer_never_counts_as_a_vote_for_either_policy():
    """ERR-026 follow-up: a denylist-style check (not matching India/US) would let HTML, an empty body or
    malformed JSON silently count as "ready" for whichever policy doesn't require matching that body. Each
    of these must be dropped as no-vote, so neither policy can be satisfied by garbage answers."""
    from atlas_engine.vpn import vpn_ready

    garbage_everywhere = await vpn_ready(
        _answer(
            dict(
                zip(
                    HOSTS,
                    ("<html>blocked</html>", "", '{"country": null}'),
                    strict=True,
                )
            )
        ),
        "not_india",
    )
    not_a_dict = await vpn_ready(
        _answer(dict(zip(HOSTS, ("[1,2,3]", "US", "US"), strict=True)))
    )  # only 2 recognised answers, below MIN_US_VOTES of 2... but both say US
    assert garbage_everywhere is False
    assert not_a_dict is True  # the 2 recognised (non-JSON "US") answers are enough on their own


async def test_a_vpn_source_with_a_proxy_but_no_proxy_robots_is_refused_not_checked_directly(
    env, site
):
    env.fetcher._proxy_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="x"))
    )
    env.fetcher._proxy_robots = None
    result = await env.fetcher.fetch(make_source(network="vpn"), site.url("/ok"))
    await env.fetcher._proxy_client.aclose()
    assert (
        result.kind == "vpn_unavailable"
        and site.count("/robots.txt") == 0
        and site.count("/ok") == 0
    )
