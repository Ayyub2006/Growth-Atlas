import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from atlas_engine.robots import RobotsCache


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(timeout=httpx.Timeout(0.4)) as c:
        yield c


@pytest.fixture
def cache(db, client, clock):
    return RobotsCache(db, client, user_agent="AtlasResearchBot/0.1", clock=clock)


async def test_missing_robots_allows(cache, robots_server):
    robots_server.status = 404
    verdict = await cache.can_fetch(robots_server.url("/anything"))
    assert verdict.allowed and not verdict.retry_later


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_or_forbidden_robots_denies_everything(cache, robots_server, status):
    robots_server.status = status
    verdict = await cache.can_fetch(robots_server.url("/anything"))
    assert not verdict.allowed and not verdict.retry_later


async def test_server_error_denies_and_asks_to_retry_later(cache, robots_server):
    robots_server.status = 500
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert not verdict.allowed and verdict.retry_later


async def test_timeout_denies_and_asks_to_retry_later(cache, robots_server):
    robots_server.delay = 1.0
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert not verdict.allowed and verdict.retry_later


async def test_failure_is_cached_briefly_then_retried(cache, robots_server, clock):
    robots_server.status = 500
    await cache.can_fetch(robots_server.url("/a"))
    await cache.can_fetch(robots_server.url("/b"))
    assert robots_server.hits == 1
    clock.now += timedelta(minutes=6)
    robots_server.status, robots_server.body = 200, "User-agent: *\nAllow: /\n"
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert verdict.allowed and robots_server.hits == 2


async def test_wildcard_rules_apply(cache, robots_server):
    robots_server.body = "User-agent: *\nDisallow: /private\n"
    assert not (await cache.can_fetch(robots_server.url("/private/x"))).allowed
    assert (await cache.can_fetch(robots_server.url("/public"))).allowed


async def test_specific_agent_group_beats_wildcard(cache, robots_server):
    robots_server.body = "User-agent: *\nAllow: /\n\nUser-agent: AtlasResearchBot\nDisallow: /\n"
    verdict = await cache.can_fetch(robots_server.url("/page"))
    assert not verdict.allowed and "robots" in verdict.reason


async def test_disallow_all_denies(cache, robots_server):
    robots_server.body = "User-agent: *\nDisallow: /\n"
    assert not (await cache.can_fetch(robots_server.url("/"))).allowed


async def test_crawl_delay_is_surfaced(cache, robots_server):
    robots_server.body = "User-agent: *\nCrawl-delay: 10\nAllow: /\n"
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert verdict.allowed and verdict.crawl_delay == 10.0


async def test_cache_hit_avoids_refetch_and_expires_after_a_day(cache, robots_server, clock):
    robots_server.body = "User-agent: *\nAllow: /\n"
    await cache.can_fetch(robots_server.url("/a"))
    await cache.can_fetch(robots_server.url("/b"))
    assert robots_server.hits == 1
    clock.now += timedelta(hours=24, seconds=1)
    await cache.can_fetch(robots_server.url("/c"))
    assert robots_server.hits == 2


async def test_html_instead_of_robots_is_unparseable_and_denies(cache, robots_server):
    robots_server.body = "<!doctype html><html><body>app shell</body></html>"
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert not verdict.allowed and "unparseable" in verdict.reason


async def test_empty_robots_allows(cache, robots_server):
    robots_server.body = "  \n"
    assert (await cache.can_fetch(robots_server.url("/a"))).allowed


async def test_concurrent_first_requests_refresh_once(cache, robots_server):
    robots_server.body = "User-agent: *\nAllow: /\n"
    robots_server.delay = 0.05
    results = await asyncio.gather(*(cache.can_fetch(robots_server.url("/a")) for _ in range(10)))
    assert all(r.allowed for r in results)
    assert robots_server.hits == 1


async def test_no_database_connection_is_held_during_the_download(
    db_url_pool, client, robots_server
):
    import time

    cache = RobotsCache(db_url_pool, client, user_agent="AtlasResearchBot/0.1")
    robots_server.delay = 0.3
    robots_server.body = "User-agent: *\nAllow: /\n"
    slow = asyncio.create_task(cache.can_fetch(robots_server.url("/a")))
    await asyncio.sleep(0.05)
    started = time.monotonic()
    async with db_url_pool.connection() as conn:
        await conn.execute("SELECT 1")
    assert time.monotonic() - started < 0.2
    assert (await slow).allowed


async def test_huge_robots_body_is_capped_while_streaming(cache, robots_server):
    robots_server.body = "User-agent: *\nDisallow: /secret\n" + "# padding\n" * 600_000
    verdict = await cache.can_fetch(robots_server.url("/secret/x"))
    assert not verdict.allowed
    assert (await cache.can_fetch(robots_server.url("/open"))).allowed


async def test_parsed_rules_cache_is_bounded_per_host(cache, robots_server, clock):
    robots_server.body = "User-agent: *\nAllow: /\n"
    for _ in range(5):
        await cache.can_fetch(robots_server.url("/a"))
        clock.now += timedelta(hours=25)
    assert len(cache._parsed) == 1


def test_host_key_is_normalised():
    from atlas_engine.robots import host_key

    assert host_key("HTTP://User:pw@Example.COM:80/x?y=1") == "http://example.com"
    assert host_key("https://example.com:8443/x") == "https://example.com:8443"


async def test_comments_with_contacts_are_not_stored_but_rules_still_apply(
    cache, robots_server, db
):
    robots_server.body = "# contact: webmaster@example.com or 9825012345\nUser-agent: *\nDisallow: /private # a@b.com\n"
    assert not (await cache.can_fetch(robots_server.url("/private/x"))).allowed
    assert (await cache.can_fetch(robots_server.url("/open"))).allowed
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT body FROM robots_cache")).fetchone())[0]
    assert "@" not in stored and "9825012345" not in stored


async def test_cr_only_line_endings_do_not_hide_rules_behind_a_comment(cache, robots_server):
    robots_server.body = "# note\rUser-agent: *\rDisallow: /private\r"
    assert not (await cache.can_fetch(robots_server.url("/private/x"))).allowed


async def test_unicode_line_separators_do_not_hide_rules_behind_a_comment(cache, robots_server):
    robots_server.body = "# note\u2028User-agent: *\u2028Disallow: /private\u2028"
    assert not (await cache.can_fetch(robots_server.url("/private/x"))).allowed


async def test_a_comment_only_file_is_denied_as_unparseable(cache, robots_server):
    robots_server.body = "# nothing but a note\n# and another\n"
    verdict = await cache.can_fetch(robots_server.url("/a"))
    assert not verdict.allowed and "unparseable" in verdict.reason
