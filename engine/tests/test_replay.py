from envkit import make_source
from test_runner import (
    LISTING_MAP,
    LISTING_OPTIONS,
    PageAdapter,
    listing_runner,
    make_runner,
    scalar,
    seed_history,
    seeded_source,
    src,
)

from atlas_engine.adapters.html_listing import HtmlListingAdapter
from atlas_engine.gate import Mode
from atlas_engine.replay import replay_quarantine


async def replay(env, adapter, source, **kw):
    return await replay_quarantine(
        env.db, env.snapshots, env.records, env.quarantine, env.projector, adapter, source, **kw
    )


async def test_a_parse_failure_is_fixed_by_replaying_with_a_working_parser(env, site):
    await make_runner(env, PageAdapter([site.url("/a")], fail_parse=True)).run(
        src(site), mode=Mode.FULL
    )
    assert (
        await env.quarantine.count_open("s") == 1
        and await scalar(env, "SELECT count(*) FROM record") == 0
    )
    summary = await replay(env, PageAdapter([]), src(site))
    assert summary.snapshots == 1 and summary.still_open == 0
    assert await scalar(env, "SELECT count(*) FROM record") == 1


async def test_replay_is_idempotent_and_a_second_pass_has_nothing_to_do(env, site):
    await make_runner(env, PageAdapter([site.url("/a")], fail_parse=True)).run(
        src(site), mode=Mode.FULL
    )
    await replay(env, PageAdapter([]), src(site))
    again = await replay(env, PageAdapter([]), src(site))
    assert again.snapshots == 0 and await scalar(env, "SELECT count(*) FROM record") == 1


async def test_replay_still_failing_parsers_stay_quarantined(env, site):
    await make_runner(env, PageAdapter([site.url("/a")], fail_parse=True)).run(
        src(site), mode=Mode.FULL
    )
    summary = await replay(env, PageAdapter([], fail_parse=True), src(site))
    assert summary.still_open == 1
    attempts = await scalar(env, "SELECT attempts FROM quarantine")
    assert attempts >= 2


async def test_drift_diverted_rows_come_back_on_replay_without_judging_drift_again(env, site):
    await seed_history(env)
    await listing_runner(env).run(seeded_source(site, "/listing12-renamed"), mode=Mode.FULL)
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 0
    observations = await scalar(env, "SELECT count(*) FROM drift_observation")
    summary = await replay(
        env, HtmlListingAdapter(), seeded_source(site, "/listing12-renamed"), include_drift=True
    )
    assert summary.snapshots == 1 and summary.still_open == 0
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 12
    assert await scalar(env, "SELECT count(*) FROM drift_observation") == observations


async def test_unusable_records_are_requarantined_not_resolved(env, site):
    source = make_source(
        adapter="html_listing",
        seeds=(site.url("/listing"),),
        options=LISTING_OPTIONS,
        field_map=LISTING_MAP,
        gazetteer="ahmedabad",
        max_depth=0,
    )
    await listing_runner(env).run(source, mode=Mode.FULL)
    before = await env.quarantine.count_open("s")
    summary = await replay(env, HtmlListingAdapter(), source)
    assert before == 1 and summary.still_open == 1
    assert await scalar(env, "SELECT count(*) FROM listing_observation") == 3


async def test_replay_never_reads_probe_evidence(env, site):
    await env.quarantine.add(
        source_id="s",
        url="https://127.0.0.1/x",
        snapshot_sha256="missing",
        stage="parse",
        error_code="x",
    )
    summary = await replay(env, PageAdapter([]), src(site))
    assert summary.snapshots == 0 and summary.skipped == 1


async def test_drift_withheld_rows_are_not_replayed_by_default(env, site):
    await seed_history(env)
    source = seeded_source(site, "/listing12-renamed")
    await listing_runner(env).run(source, mode=Mode.FULL)
    summary = await replay(env, HtmlListingAdapter(), source)
    assert (
        summary.snapshots == 0
        and await scalar(env, "SELECT count(*) FROM listing_observation") == 0
    )
    assert await env.quarantine.count_open("s") == 1


async def test_identical_bytes_under_two_urls_are_both_replayed(env, site):
    seeds = [site.url("/a"), site.url("/b")]
    await make_runner(env, PageAdapter(seeds, fail_parse=True)).run(src(site), mode=Mode.FULL)
    assert await env.quarantine.count_open("s") == 2
    summary = await replay(env, PageAdapter([]), src(site))
    assert summary.still_open == 0 and await scalar(env, "SELECT count(*) FROM record") == 2


async def test_a_replay_that_cannot_read_a_snapshot_leaves_the_rows_open(env, site, monkeypatch):
    await make_runner(env, PageAdapter([site.url("/a")], fail_parse=True)).run(
        src(site), mode=Mode.FULL
    )

    async def broken_read(self, ref):
        raise OSError("disk gone")

    monkeypatch.setattr(type(env.snapshots), "read", broken_read)
    summary = await replay(env, PageAdapter([]), src(site))
    assert summary.still_open == 1
