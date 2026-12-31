from envkit import UA, make_source

from atlas_engine.config import ConsentStatus


async def snapshot_count(env) -> int:
    async with env.db.connection() as conn:
        return (await (await conn.execute("SELECT count(*) FROM snapshot")).fetchone())[0]


async def test_ok_page_is_stored_and_timed(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/ok"))
    assert result.kind == "ok" and result.status == 200
    assert result.snapshot is not None and b"3 BHK" in await env.snapshots.read(result.snapshot)
    assert result.timings.total_ms >= 0 and result.timings.bytes > 0


async def test_gate_denial_makes_no_network_call(env, site):
    result = await env.fetcher.fetch(make_source(ConsentStatus.EXCLUDED), site.url("/ok"))
    assert result.kind == "gate_denied"
    assert site.hits == {}


async def test_host_outside_allow_list_is_refused(env, site):
    src = make_source(hosts=("example.com",))
    result = await env.fetcher.fetch(src, site.url("/ok"))
    assert result.kind == "gate_denied" and "allow-list" in result.reason
    assert site.hits == {}


async def test_robots_disallowed_url_is_never_requested(env, site):
    site.robots_status, site.robots_body = 200, "User-agent: *\nDisallow: /\n"
    result = await env.fetcher.fetch(make_source(), site.url("/ok"))
    assert result.kind == "robots_denied" and site.count("/ok") == 0


async def test_robots_crawl_delay_raises_the_floor(env, site, ft):
    site.robots_status, site.robots_body = 200, "User-agent: *\nCrawl-delay: 20\nAllow: /\n"
    await env.fetcher.fetch(make_source(), site.url("/a"))
    start = ft.t
    await env.fetcher.fetch(make_source(), site.url("/b"))
    assert ft.t - start >= 20.0


async def test_probe_mode_spaces_requests_by_ten_seconds(env, site, ft):
    src = make_source(ConsentStatus.PENDING)
    await env.fetcher.fetch(src, site.url("/a"))
    start = ft.t
    await env.fetcher.fetch(src, site.url("/b"))
    assert ft.t - start >= 10.0


async def test_probe_snapshots_are_evidence_only(env, site):
    await env.fetcher.fetch(make_source(ConsentStatus.PENDING), site.url("/ok"))
    async with env.db.connection() as conn:
        row = await (await conn.execute("SELECT evidence_only FROM snapshot")).fetchone()
    assert row[0] is True


async def test_redirect_to_foreign_host_is_refused(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/redirect-foreign"))
    assert result.kind == "redirect_refused"
    assert site.count("/ok") == 0


async def test_redirect_within_allow_list_is_followed(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/redirect-ok"))
    assert result.kind == "ok" and result.final_url.endswith("/ok")


async def test_redirect_loop_is_cut_off(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/redirect-loop"))
    assert result.kind == "redirect_refused" and "too many" in result.reason
    assert site.count("/redirect-loop") <= 6


async def test_oversized_body_is_aborted(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/huge"))
    assert result.kind == "too_large" and result.snapshot is None


async def test_gzip_bomb_is_aborted_by_decoded_size(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/bomb"))
    assert result.kind == "too_large"


async def test_unsupported_content_type_is_not_stored(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/image"))
    assert result.kind == "other" and await snapshot_count(env) == 0


async def test_conditional_get_returns_not_modified_without_new_snapshot(env, site):
    first = await env.fetcher.fetch(make_source(), site.url("/etag"))
    second = await env.fetcher.fetch(make_source(), site.url("/etag"))
    assert first.kind == "ok" and second.kind == "not_modified"
    assert await snapshot_count(env) == 1


async def test_not_modified_still_counts_against_the_daily_budget(env, site):
    src = make_source(daily_budget=2)
    await env.fetcher.fetch(src, site.url("/etag"))
    await env.fetcher.fetch(src, site.url("/etag"))
    third = await env.fetcher.fetch(src, site.url("/etag"))
    assert third.kind == "gate_denied" and "budget" in third.reason


async def test_429_backs_off_and_three_in_a_row_open_the_breaker(env, site):
    src = make_source()
    for _ in range(3):
        assert (await env.fetcher.fetch(src, site.url("/limited"))).kind == "rate_limited"
    assert env.limiter.interval("127.0.0.1") > 3.0
    hits_before = site.count("/limited")
    result = await env.fetcher.fetch(src, site.url("/limited"))
    assert result.kind == "breaker_open" and site.count("/limited") == hits_before


async def test_challenge_page_with_200_is_blocked_and_never_stored(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/challenge"))
    assert result.kind == "blocked" and await snapshot_count(env) == 0


async def test_block_in_probe_mode_marks_the_source_blocked(env, site):
    src = make_source(ConsentStatus.PENDING)
    result = await env.fetcher.fetch(src, site.url("/challenge"))
    assert result.kind == "blocked"
    again = await env.fetcher.fetch(src, site.url("/ok"))
    assert again.kind == "gate_denied" and "blocked" in again.reason
    assert site.count("/ok") == 0


async def test_timeout_is_an_error_not_a_block(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/slow"))
    assert result.kind == "error"
    assert await env.breaker.state("127.0.0.1") == "closed"


async def test_user_agent_is_honest_and_exact(env, site):
    await env.fetcher.fetch(make_source(), site.url("/ok"))
    assert set(site.ua_seen) == {UA}


async def test_a_failing_robots_fetch_is_unavailable_not_denied(env, site):
    site.robots_status = 500
    result = await env.fetcher.fetch(make_source(), site.url("/ok"))
    assert result.kind == "robots_unavailable" and site.count("/ok") == 0


async def test_probe_follows_at_most_one_redirect(env, site):
    src = make_source(ConsentStatus.PENDING)
    result = await env.fetcher.fetch(src, site.url("/chain1"))
    assert result.kind == "redirect_refused" and "probe" in result.reason
    assert site.count("/ok") == 0


async def test_full_mode_follows_a_redirect_chain(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/chain1"))
    assert result.kind == "ok" and result.final_url.endswith("/ok")


async def test_stop_event_interrupts_a_long_rate_limit_wait(env, site):
    import asyncio

    from envkit import build_env

    from atlas_engine.ratelimit import HostLimiter

    slow = HostLimiter(min_interval=3600, concurrency=1, jitter=0)
    built = build_env(env.db, env.gate._root, env.ft, env.wall, limiter=slow)
    try:
        src = make_source()
        assert (await built.fetcher.fetch(src, site.url("/a"))).kind == "ok"
        stop = asyncio.Event()
        task = asyncio.create_task(built.fetcher.fetch(src, site.url("/b"), stop=stop))
        await asyncio.sleep(0.2)
        stop.set()
        result = await asyncio.wait_for(task, 2.0)
        assert result.kind == "stopped" and site.count("/b") == 0
    finally:
        await built.client.aclose()


async def test_a_corrupt_pdf_is_extract_failed_and_never_crashes_the_fetch(env, site):
    result = await env.fetcher.fetch(make_source(), site.url("/badpdf"))
    assert result.kind == "extract_failed" and result.snapshot is None


async def test_a_source_that_ignores_robots_by_owner_policy_is_fetched_despite_disallow(env, site):
    site.robots_status, site.robots_body = 200, "User-agent: *\nDisallow: /\n"
    result = await env.fetcher.fetch(make_source(ignore_robots=True), site.url("/ok"))
    assert result.kind == "ok" and site.count("/ok") == 1


def test_ignoring_robots_requires_a_decision_file():
    import pytest

    from atlas_engine.config import SourceConfig

    with pytest.raises(ValueError, match="ignore_robots"):
        SourceConfig(
            id="s",
            tier="B",
            consent="pending_consent",
            hosts=("h.example",),
            adapter="sitemap",
            ignore_robots=True,
        )
