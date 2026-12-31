import asyncio
from datetime import timedelta

import pytest
from envkit import make_source, write_decision

from atlas_engine.adapters.base import ParsedSnapshot, Record
from atlas_engine.config import ConsentStatus
from atlas_engine.gate import Mode
from atlas_engine.metrics import summarize
from atlas_engine.runner import Runner, RunRefused


class PageAdapter:
    name = "test"
    version = "1"

    def __init__(self, seeds, discover=None, on_parse=None, fail_parse=False):
        self._seeds, self._discover = list(seeds), discover or {}
        self._on_parse, self._fail_parse = on_parse, fail_parse

    def seeds(self, src):
        return self._seeds

    def discover(self, snap: ParsedSnapshot, src=None):
        return self._discover.get(snap.url, [])

    def parse(self, snap: ParsedSnapshot, src=None):
        if self._fail_parse:
            raise ValueError("selector broke")
        if self._on_parse:
            self._on_parse()
        return [
            Record(
                snap.source_id,
                snap.url,
                "page",
                {"len": len(snap.body)},
                snap.fetched_at,
                snap.snapshot_sha256,
                self.version,
            )
        ]


def make_runner(env, adapter) -> Runner:
    return Runner(
        pool=env.db,
        fetcher=env.fetcher,
        frontier=env.frontier,
        snapshots=env.snapshots,
        records=env.records,
        quarantine=env.quarantine,
        projector=env.projector,
        adapters={"test": adapter},
        clock=env.wall,
        monotonic=env.ft.clock,
    )


def src(site, consent=ConsentStatus.APPROVED, **kw):
    return make_source(consent, adapter="test", **kw)


async def scalar(env, sql):
    async with env.db.connection() as conn:
        return (await (await conn.execute(sql)).fetchone())[0]


async def test_probe_stops_at_four_urls_and_keeps_only_evidence(env, site):
    seeds = [site.url(p) for p in ("/a", "/b", "/c", "/ok", "/etag", "/gone")]
    runner = make_runner(env, PageAdapter(seeds))
    summary = await runner.run(src(site, ConsentStatus.PENDING), mode=Mode.PROBE)
    assert summary.requests == 4 and summary.stopped_reason == "probe_complete"
    assert site.count("/etag") == 0 and site.count("/gone") == 0
    assert await scalar(env, "SELECT count(*) FROM snapshot WHERE NOT evidence_only") == 0
    assert await scalar(env, "SELECT count(*) FROM record") == 0


async def test_full_run_on_a_pending_source_is_refused(env, site):
    runner = make_runner(env, PageAdapter([site.url("/a")]))
    with pytest.raises(RunRefused):
        await runner.run(src(site, ConsentStatus.PENDING), mode=Mode.FULL)
    assert site.hits == {}


async def test_full_run_fetches_parses_and_completes_every_seed(env, site):
    seeds = [site.url(p) for p in ("/a", "/b", "/c")]
    summary = await make_runner(env, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    assert summary.counts == {"ok": 3} and summary.stopped_reason == "queue_empty"
    assert summary.records_saved == 3 and summary.bytes > 0
    assert (await env.frontier.counts("s"))["done"] == 3


async def test_a_second_run_resumes_without_refetching_done_urls(env, site):
    seeds = [site.url(p) for p in ("/a", "/b", "/c")]
    runner = make_runner(env, PageAdapter(seeds))
    first = await runner.run(src(site), mode=Mode.FULL, max_items=2)
    assert first.requests == 2 and first.stopped_reason == "max_items"
    second = await runner.run(src(site), mode=Mode.FULL)
    assert second.requests == 1
    assert [site.count(p) for p in ("/a", "/b", "/c")] == [1, 1, 1]


async def test_graceful_stop_leaves_nothing_leased(env, site):
    stop = asyncio.Event()
    seeds = [site.url(p) for p in ("/a", "/b", "/c")]
    runner = make_runner(env, PageAdapter(seeds, on_parse=stop.set))
    summary = await runner.run(src(site), mode=Mode.FULL, stop=stop)
    counts = await env.frontier.counts("s")
    assert summary.stopped_reason == "stopped"
    assert counts["leased"] == 0 and counts["done"] == 1 and counts["pending"] == 2


async def test_breaker_open_stops_that_source_but_not_another_host(env, site):
    seeds = [site.url(f"/limited?i={i}") for i in range(5)]
    blocked = await make_runner(env, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    assert blocked.stopped_reason == "breaker_open" and blocked.counts["rate_limited"] == 3
    counts = await env.frontier.counts("s")
    assert counts["leased"] == 0 and counts["pending"] == 5
    other = make_source(
        adapter="test",
        id="other",
        hosts=("localhost",),
        decision_file=write_decision(env.gate._root, "other"),
    )
    ok_seed = f"http://localhost:{site.port}/ok"
    good = await make_runner(env, PageAdapter([ok_seed])).run(other, mode=Mode.FULL)
    assert good.counts == {"ok": 1}


async def test_discovered_links_are_queued_in_full_mode_only_and_stay_on_host(env, site):
    discover = {site.url("/a"): [site.url("/b"), f"http://localhost:{site.port}/c"]}
    summary = await make_runner(env, PageAdapter([site.url("/a")], discover)).run(
        src(site), mode=Mode.FULL
    )
    assert summary.requests == 2 and site.count("/b") == 1 and site.count("/c") == 0


async def test_probe_does_not_follow_discovered_links(env, site):
    discover = {site.url("/a"): [site.url("/b")]}
    runner = make_runner(env, PageAdapter([site.url("/a")], discover))
    summary = await runner.run(src(site, ConsentStatus.PENDING), mode=Mode.PROBE)
    assert summary.requests == 1 and site.count("/b") == 0


async def test_block_in_probe_ends_the_run_and_blocks_the_source(env, site):
    seeds = [site.url("/challenge"), site.url("/a")]
    runner = make_runner(env, PageAdapter(seeds))
    summary = await runner.run(src(site, ConsentStatus.PENDING), mode=Mode.PROBE)
    assert summary.stopped_reason == "blocked" and summary.requests == 1
    assert site.count("/a") == 0


async def test_server_error_is_retried_later_with_backoff(env, site):
    runner = make_runner(env, PageAdapter([site.url("/flaky")]))
    first = await runner.run(src(site), mode=Mode.FULL)
    assert first.counts == {"server_error": 1}
    assert (await env.frontier.counts("s"))["pending"] == 1
    env.wall.advance(seconds=31)
    second = await runner.run(src(site), mode=Mode.FULL)
    assert second.counts == {"ok": 1}


async def test_parse_failure_keeps_the_snapshot_and_completes_the_item(env, site):
    runner = make_runner(env, PageAdapter([site.url("/a")], fail_parse=True))
    summary = await runner.run(src(site), mode=Mode.FULL)
    assert summary.counts == {"ok": 1} and summary.parse_errors == 1
    assert await scalar(env, "SELECT count(*) FROM snapshot") == 1
    assert (await env.frontier.counts("s"))["done"] == 1


async def test_request_log_never_stores_query_strings(env, site):
    runner = make_runner(env, PageAdapter([site.url("/a?owner=x@y.com&tel=9825012345")]))
    await runner.run(src(site), mode=Mode.FULL)
    leaked = await scalar(
        env, "SELECT count(*) FROM request_log WHERE path LIKE '%?%' OR path LIKE '%@%'"
    )
    assert leaked == 0


async def test_summary_percentiles_and_rate(env):
    async with env.db.connection() as conn:
        run_id = (
            await (
                await conn.execute(
                    "INSERT INTO run (source_id, mode, started_at, ended_at, status, stopped_reason) "
                    "VALUES ('s','full', %s, %s, 'finished', 'queue_empty') RETURNING id",
                    (env.wall.now, env.wall.now + timedelta(minutes=2)),
                )
            ).fetchone()
        )[0]
        for i in range(1, 101):
            await conn.execute(
                "INSERT INTO request_log (run_id, source_id, host, url_fp, path, status, kind, "
                "wait_ms, ttfb_ms, total_ms, bytes, at) VALUES (%s,'s','h','f','/p',200,'ok',0,1,%s,10,%s)",
                (run_id, float(i), env.wall.now),
            )
    summary = await summarize(env.db, run_id)
    assert summary.requests == 100 and summary.counts == {"ok": 100} and summary.bytes == 1000
    assert summary.p50_ms == pytest.approx(50.5) and summary.p95_ms == pytest.approx(95.05)
    assert summary.req_per_min == pytest.approx(50.0)


async def test_request_log_redacts_contacts_that_appear_in_paths(env, site):
    runner = make_runner(env, PageAdapter([site.url("/who/a@b.com"), site.url("/call/9825012345")]))
    await runner.run(src(site), mode=Mode.FULL)
    leaked = await scalar(
        env,
        "SELECT count(*) FROM request_log WHERE path LIKE '%a@b.com%' OR path LIKE '%9825012345%'",
    )
    assert leaked == 0


def test_clean_reason_redacts_before_truncating():
    from atlas_engine.runner import clean_reason

    cleaned = clean_reason("x" * 190 + " a@example.com and 9825012345")
    assert len(cleaned) <= 200 and "@" not in cleaned and "9825" not in cleaned


async def test_robots_unavailable_stops_the_run_and_never_kills_the_queue(env, site):
    site.robots_status = 500
    seeds = [site.url(p) for p in ("/a", "/b", "/c")]
    summary = await make_runner(env, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    counts = await env.frontier.counts("s")
    assert summary.stopped_reason == "robots_unavailable"
    assert counts["dead"] == 0 and counts["pending"] == 3 and counts["leased"] == 0
    assert site.hits.get("/a", 0) == 0


async def test_discovered_urls_with_contacts_are_refused_and_counted(env, site):
    bad = site.url("/a") + "?owner=x%40y.com&tel=9825012345"
    discover = {site.url("/a"): [bad, site.url("/b")]}
    summary = await make_runner(env, PageAdapter([site.url("/a")], discover)).run(
        src(site), mode=Mode.FULL
    )
    assert summary.urls_refused == 1 and summary.requests == 2
    leaked = await scalar(env, "SELECT count(*) FROM queue WHERE url ~ '@|%40|[6-9][0-9]{9}'")
    assert leaked == 0


async def test_seed_urls_with_contacts_are_refused_too(env, site):
    seeds = [site.url("/a?tel=9825012345"), site.url("/b")]
    summary = await make_runner(env, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    assert summary.urls_refused == 1 and summary.requests == 1


async def test_a_second_concurrent_run_for_the_same_source_is_refused(env, site):
    import asyncio

    from envkit import build_env

    from atlas_engine.ratelimit import HostLimiter

    built = build_env(
        env.db,
        env.gate._root,
        env.ft,
        env.wall,
        limiter=HostLimiter(min_interval=3600, concurrency=1, jitter=0),
    )
    seeds = [site.url("/a"), site.url("/b")]
    stop = asyncio.Event()
    first = asyncio.create_task(
        make_runner(built, PageAdapter(seeds)).run(src(site), mode=Mode.FULL, stop=stop)
    )
    await asyncio.sleep(0.4)
    try:
        with pytest.raises(RunRefused, match="already running"):
            await make_runner(built, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    finally:
        stop.set()
        await asyncio.wait_for(first, 5)
        await built.client.aclose()


async def test_a_lease_is_kept_alive_while_a_slow_fetch_is_in_progress(env, site):
    import asyncio

    from atlas_engine.fetcher import FetchResult, Timings
    from atlas_engine.frontier import Frontier

    class SlowFetcher:
        async def fetch(self, src, url, stop=None):
            await asyncio.sleep(1.6)
            return FetchResult("not_modified", 304, None, Timings(), "http 304", url)

    frontier = Frontier(env.db)
    runner = Runner(
        pool=env.db,
        fetcher=SlowFetcher(),
        frontier=frontier,
        snapshots=env.snapshots,
        records=env.records,
        quarantine=env.quarantine,
        adapters={"test": PageAdapter([site.url("/a")])},
        lease_seconds=0.6,
    )
    task = asyncio.create_task(runner.run(src(site), mode=Mode.FULL))
    await asyncio.sleep(1.2)
    assert await frontier.reclaim_expired() == 0
    assert (await frontier.counts("s"))["leased"] == 1
    summary = await asyncio.wait_for(task, 5)
    assert summary.counts == {"not_modified": 1}


async def test_runs_left_running_by_a_killed_process_are_marked_abandoned(env, site):
    async with env.db.connection() as conn:
        await conn.execute(
            "INSERT INTO run (source_id, mode, started_at) VALUES ('s', 'full', %s)",
            (env.wall.now,),
        )
    await make_runner(env, PageAdapter([site.url("/a")])).run(src(site), mode=Mode.FULL)
    row = await scalar(
        env, "SELECT count(*) FROM run WHERE status = 'crashed' AND stopped_reason = 'abandoned'"
    )
    assert row == 1


async def test_discovery_depth_is_capped_by_max_depth(env, site):
    discover = {
        site.url("/a"): [site.url("/b")],
        site.url("/b"): [site.url("/c")],
        site.url("/c"): [site.url("/ok")],
    }
    summary = await make_runner(env, PageAdapter([site.url("/a")], discover)).run(
        src(site, max_depth=2), mode=Mode.FULL
    )
    assert summary.requests == 3 and site.count("/ok") == 0


async def q_rows(env):
    async with env.db.connection() as conn:
        return await (
            await conn.execute("SELECT stage, error_code FROM quarantine ORDER BY stage")
        ).fetchall()


async def test_a_parse_exception_is_quarantined_and_the_run_continues(env, site):
    runner = make_runner(env, PageAdapter([site.url("/a"), site.url("/b")], fail_parse=True))
    summary = await runner.run(src(site), mode=Mode.FULL)
    assert summary.counts == {"ok": 2} and summary.parse_errors == 2
    assert {stage for stage, _ in await q_rows(env)} == {"parse"}
    assert (await env.frontier.counts("s"))["done"] == 2


async def test_a_storage_failure_is_quarantined_separately_from_parsing(env, site, monkeypatch):
    async def broken_save(self, records):
        raise RuntimeError("db hiccup")

    monkeypatch.setattr(type(env.records), "save", broken_save)
    summary = await make_runner(env, PageAdapter([site.url("/a")])).run(src(site), mode=Mode.FULL)
    assert [stage for stage, _ in await q_rows(env)] == ["store"]
    assert summary.parse_errors == 1


class ExplodingDiscover(PageAdapter):
    def discover(self, snap, src=None):
        raise ValueError("bad links")


async def test_a_discover_failure_keeps_the_records(env, site):
    summary = await make_runner(env, ExplodingDiscover([site.url("/a")])).run(
        src(site), mode=Mode.FULL
    )
    assert [stage for stage, _ in await q_rows(env)] == ["discover"]
    assert summary.records_saved == 1


async def test_an_item_whose_quarantine_write_also_fails_is_released_not_completed(
    env, site, monkeypatch
):
    async def broken_add(self, **kwargs):
        raise RuntimeError("quarantine down")

    monkeypatch.setattr(type(env.quarantine), "add", broken_add)
    runner = make_runner(env, PageAdapter([site.url("/a")], fail_parse=True))
    await runner.run(src(site), mode=Mode.FULL)
    counts = await env.frontier.counts("s")
    assert counts["done"] == 0 and counts["pending"] == 1 and counts["leased"] == 0


async def test_extract_failed_pages_are_quarantined_and_the_run_continues(env, site):
    seeds = [site.url("/badpdf"), site.url("/a")]
    summary = await make_runner(env, PageAdapter(seeds)).run(src(site), mode=Mode.FULL)
    assert summary.counts == {"extract_failed": 1, "ok": 1}
    assert [stage for stage, _ in await q_rows(env)] == ["extract"]


async def test_a_sniff_mismatch_is_quarantined_with_its_own_error_code(env, site):
    from atlas_engine.adapters.gujrera_json import GujreraJsonAdapter

    adapter = GujreraJsonAdapter()
    runner = Runner(
        pool=env.db,
        fetcher=env.fetcher,
        frontier=env.frontier,
        snapshots=env.snapshots,
        records=env.records,
        quarantine=env.quarantine,
        adapters={"test": adapter},
        clock=env.wall,
        monotonic=env.ft.clock,
    )
    adapter.seeds = lambda s: [site.url("/a")]
    await runner.run(src(site), mode=Mode.FULL)
    rows = await q_rows(env)
    assert rows == [("parse", "SniffMismatch")]


LISTING_OPTIONS = {
    "item": "div.card",
    "fields": {
        "title": "a.t",
        "price": "span.price",
        "area": "span.area",
        "locality": "span.loc",
        "link": "a.t@href",
    },
}
LISTING_MAP = {
    "title": "title",
    "price": "price",
    "area": "area",
    "locality": "locality",
    "link": "link",
}


def listing_runner(env):
    from atlas_engine.adapters.html_listing import HtmlListingAdapter

    return Runner(
        pool=env.db,
        fetcher=env.fetcher,
        frontier=env.frontier,
        snapshots=env.snapshots,
        records=env.records,
        quarantine=env.quarantine,
        projector=env.projector,
        drift=env.drift,
        adapters={"html_listing": HtmlListingAdapter()},
        clock=env.wall,
        monotonic=env.ft.clock,
    )


def listing_source(site, **kw):
    return make_source(
        adapter="html_listing",
        seeds=(site.url("/listing"),),
        options=LISTING_OPTIONS,
        field_map=LISTING_MAP,
        gazetteer="ahmedabad",
        max_depth=0,
        **kw,
    )


async def test_a_listing_page_flows_from_html_to_typed_rows_and_quarantine(env, site):
    summary = await listing_runner(env).run(listing_source(site), mode=Mode.FULL)
    assert summary.counts == {"ok": 1} and summary.records_saved == 4 and summary.projected == 3
    typed = await scalar(
        env, "SELECT count(*) FROM listing_observation WHERE locality_key IS NOT NULL"
    )
    assert typed == 3
    assert (
        await scalar(env, "SELECT price_inr FROM listing_observation WHERE locality_key = 'sanand'")
        == 12000000
    )
    assert [s for s, _ in await q_rows(env)] == ["project"]
    assert await scalar(env, "SELECT projected FROM run ORDER BY id DESC LIMIT 1") == 3


async def test_sources_without_a_field_map_are_not_projected(env, site):
    summary = await make_runner(env, PageAdapter([site.url("/a")])).run(src(site), mode=Mode.FULL)
    assert summary.projected == 0
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 0


async def seed_history(env, source_id="s", runs=6):
    from atlas_engine.formats.drift import DriftMonitor

    monitor = DriftMonitor(env.db, clock=env.wall)
    for run_id in range(1000, 1000 + runs):
        await monitor.observe(
            source_id,
            run_id,
            12,
            {"title": 12, "price": 12, "area": 12, "locality": 12, "link": 12},
            {},
        )
        env.wall.advance(hours=1)


def seeded_source(site, path):
    return make_source(
        adapter="html_listing",
        seeds=(site.url(path),),
        options=LISTING_OPTIONS,
        field_map=LISTING_MAP,
        gazetteer="ahmedabad",
        max_depth=0,
    )


async def test_a_healthy_page_passes_drift_and_keeps_its_typed_rows(env, site):
    await seed_history(env)
    summary = await listing_runner(env).run(seeded_source(site, "/listing12"), mode=Mode.FULL)
    assert summary.projected == 12 and summary.drift_warnings == 0
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 12


async def test_a_collapsed_price_selector_diverts_the_run_to_quarantine_but_keeps_staging(
    env, site
):
    await seed_history(env)
    summary = await listing_runner(env).run(
        seeded_source(site, "/listing12-renamed"), mode=Mode.FULL
    )
    assert summary.drift_warnings >= 1
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 0
    assert await scalar(env, "SELECT count(*) FROM record") == 12
    assert [s for s, _ in await q_rows(env)] == ["drift"]
    assert await scalar(env, "SELECT drift_warnings FROM run ORDER BY id DESC LIMIT 1") >= 1


class TimeoutThenFetcher:
    def __init__(self, reason):
        self.reason = reason

    async def fetch(self, src, url, stop=None):
        from atlas_engine.fetcher import FetchResult, Timings

        return FetchResult("extract_failed", 200, None, Timings(), self.reason, url)


async def run_with_extract_failure(env, site, reason):
    runner = Runner(
        pool=env.db,
        fetcher=TimeoutThenFetcher(reason),
        frontier=env.frontier,
        snapshots=env.snapshots,
        records=env.records,
        quarantine=env.quarantine,
        adapters={"test": PageAdapter([site.url("/a")])},
        clock=env.wall,
        monotonic=env.ft.clock,
    )
    await runner.run(src(site), mode=Mode.FULL)
    return await env.frontier.counts("s")


async def test_a_sandbox_timeout_is_retried_later_not_failed_forever(env, site):
    counts = await run_with_extract_failure(env, site, "worker exceeded 30s and was killed")
    assert counts["dead"] == 0 and counts["pending"] == 1
    assert [s for s, _ in await q_rows(env)] == ["extract"]


async def test_a_genuinely_corrupt_body_is_still_failed_and_quarantined(env, site):
    counts = await run_with_extract_failure(env, site, "worker raised PdfminerException")
    assert counts["dead"] == 1


async def test_a_site_that_stops_yielding_cards_raises_a_drift_block(env, site):
    await seed_history(env)
    summary = await listing_runner(env).run(seeded_source(site, "/empty-listing"), mode=Mode.FULL)
    assert summary.records_saved == 0 and summary.drift_warnings == 1


async def test_a_run_that_fetched_no_pages_is_not_judged_for_drift(env, site):
    await seed_history(env)
    empty = make_source(
        adapter="html_listing",
        seeds=(),
        options=LISTING_OPTIONS,
        field_map=LISTING_MAP,
        gazetteer="ahmedabad",
        max_depth=0,
    )
    summary = await listing_runner(env).run(empty, mode=Mode.FULL)
    assert summary.requests == 0 and summary.drift_warnings == 0


async def test_unsupported_content_is_quarantined_not_silently_dropped(env, site):
    summary = await make_runner(env, PageAdapter([site.url("/image")])).run(
        src(site), mode=Mode.FULL
    )
    assert summary.counts == {"other": 1}
    assert [stage for stage, _ in await q_rows(env)] == ["extract"]


@pytest.mark.asyncio
async def test_a_queued_url_outside_the_source_scope_is_failed_without_being_fetched(db):
    from types import SimpleNamespace

    from atlas_engine.config import SourceConfig
    from atlas_engine.runner import Runner

    src = SourceConfig(
        id="scoped", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap",
        options={"url_allow": [r"/projects/[^/]+$"]},
    )  # fmt: skip
    fetched, failed = [], []

    class Fetcher:
        async def fetch(self, *a):
            fetched.append(a)

    class Frontier:
        async def fail(self, item_id, *, retry_in, reason):
            failed.append(reason)

        async def extend(self, *a): ...

    runner = Runner.__new__(Runner)
    runner._fetcher, runner._frontier = Fetcher(), Frontier()
    item = SimpleNamespace(id=1, url="https://h.example/blogs/post", depth=1, priority=0)
    stop = await runner._process(src, None, 1, item, SimpleNamespace(), None)
    assert stop is None and fetched == [] and failed == ["out_of_scope"]


def test_stop_when_no_new_is_switched_off_for_a_full_sweep():
    from atlas_engine.config import SourceConfig
    from atlas_engine.runner import Runner

    src = SourceConfig(
        id="s",
        tier="A",
        consent="pending_consent",
        hosts=("h.example",),
        adapter="sitemap",
        options={"stop_when_no_new": True},
    )
    plain = SourceConfig(
        id="s", tier="A", consent="pending_consent", hosts=("h.example",), adapter="sitemap"
    )
    daily, weekly = Runner.__new__(Runner), Runner.__new__(Runner)
    daily._full_sweep, weekly._full_sweep = False, True
    assert daily._stops_on_no_new(src) is True
    assert weekly._stops_on_no_new(src) is False  # the weekly full sweep walks every page
    assert daily._stops_on_no_new(plain) is False
