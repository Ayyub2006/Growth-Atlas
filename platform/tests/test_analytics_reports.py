"""Plan 3 Task 7c: rollups, the admin read reports, and the scheduled maintenance job.

Events are written straight into analytics.event (the collector has its own tests); every report
is then read through the same functions the admin API serves.
"""

import itertools
import logging
from datetime import UTC, date, datetime, timedelta

import pytest

from atlas_platform.analytics import maint, reports, rollup

TODAY = date(2026, 11, 25)
_ids = itertools.count(1)


def ev(pg, etype="page_view", day=TODAY, hour=10, anon=None, **kw):
    """One raw event. `anon` defaults to a fresh visitor each call."""
    t = datetime(day.year, day.month, day.day, hour, 5, tzinfo=UTC)
    row = {
        "received_at": t, "day": day, "event_type": etype, "page_path": "/p",
        "anon_id": anon or f"anon{next(_ids):028d}", "consent": "none", "device": "desktop",
        "browser": "Chrome", "os": "Windows", "referrer_domain": "direct", "is_bot": False,
    } | kw  # fmt: skip
    cols = ", ".join(row)
    pg.execute(
        f"INSERT INTO analytics.event ({cols}) VALUES ({', '.join(['%s'] * len(row))})",
        [row[c] if c != "props" else _json(row[c]) for c in row],
    )


def _json(v):
    from psycopg.types.json import Jsonb

    return Jsonb(v)


@pytest.fixture(autouse=True)
def _clean(pg):
    for t in ("event", "rollup_hour", "rollup_day", "job_run"):
        pg.execute(f"DELETE FROM analytics.{t}")
    pg.execute("SELECT analytics.ensure_event_partitions(date '2026-11-01', 2)")


# ---- rollups ---------------------------------------------------------------------------------


def test_rollup_counts_events_and_uniques_by_dimension(pg):
    ev(pg, anon="a1", page_path="/a", area_path="g/a/bopal", referrer_domain="google.com")
    ev(pg, anon="a1", page_path="/a", area_path="g/a/bopal", referrer_domain="google.com")
    ev(pg, anon="a2", page_path="/a", area_path="g/a/bopal", referrer_domain="google.com")
    ev(pg, anon="a3", page_path="/b", device="mobile")
    assert rollup.run(pg, TODAY) > 0
    got = {
        (r[0], r[1], r[2], r[3]): (r[4], r[5])
        for r in pg.execute(
            "SELECT page_path, area_path, source, device, events, visitors "
            "FROM analytics.rollup_day WHERE day=%s AND event_type='page_view'",
            (TODAY,),
        )
    }
    assert got[("/a", "g/a/bopal", "google.com", "desktop")] == (3, 2)
    assert got[("/b", "", "direct", "mobile")] == (1, 1)


def test_hourly_rollup_uses_utc_hours(pg):
    ev(pg, hour=10)  # 10:05 UTC = 15:35 IST
    rollup.run(pg, TODAY)
    hours = [r[0] for r in pg.execute("SELECT DISTINCT hour FROM analytics.rollup_hour")]
    assert hours == [datetime(2026, 11, 25, 10, 0, tzinfo=UTC)]


def test_bots_are_excluded_from_rollups(pg):
    ev(pg, anon="h1")
    ev(pg, anon="b1", is_bot=True)
    ev(pg, anon="b2", is_bot=True)
    rollup.run(pg, TODAY)
    assert pg.execute("SELECT sum(events) FROM analytics.rollup_day").fetchone()[0] == 1
    assert pg.execute("SELECT sum(events) FROM analytics.rollup_hour").fetchone()[0] == 1


def test_rollup_is_idempotent(pg):
    ev(pg)
    rollup.run(pg, TODAY)
    rollup.run(pg, TODAY)
    assert pg.execute("SELECT sum(events) FROM analytics.rollup_day").fetchone()[0] == 1


# ---- reports ---------------------------------------------------------------------------------


def test_traffic_by_each_dimension(pg):
    ev(pg, page_path="/a", area_path="g/a/bopal", referrer_domain="google.com", device="mobile")
    ev(pg, page_path="/a", area_path="g/a/bopal", referrer_domain="google.com", device="mobile")
    ev(pg, page_path="/b", device="desktop")
    ev(pg, "engaged_time", page_path="/a")  # not a page view
    ev(pg, page_path="/bot", is_bot=True)
    rollup.run(pg, TODAY)

    def top(by):
        return {r["key"]: r["events"] for r in reports.traffic(pg, by, 7, TODAY)}

    assert top("page") == {"/a": 2, "/b": 1}
    assert top("area") == {"g/a/bopal": 2, "(none)": 1}
    assert top("source") == {"google.com": 2, "direct": 1}
    assert top("device") == {"mobile": 2, "desktop": 1}
    with pytest.raises(ValueError):
        reports.traffic(pg, "ip", 7, TODAY)


def test_top_and_zero_result_searches(pg):
    for _ in range(3):
        ev(pg, "search", search_query="2 bhk bopal", results=12)
    for _ in range(2):
        ev(pg, "search", search_query="villa gota", results=0)
    ev(pg, "search", search_query="villa gota", results=4)  # sometimes finds something
    ev(pg, "search", search_query="plot sanand", results=0)
    ev(pg, "search", search_query="ghost", results=0, is_bot=True)
    got = reports.searches(pg, 7, TODAY)
    assert [(r["query"], r["searches"]) for r in got["top"]] == [
        ("2 bhk bopal", 3), ("villa gota", 3), ("plot sanand", 1),
    ]  # fmt: skip
    assert got["zero_results"] == [
        {"query": "villa gota", "searches": 3, "zero_result_searches": 2},
        {"query": "plot sanand", "searches": 1, "zero_result_searches": 1},
    ]


def test_funnel_counts_visitors_who_reached_each_stage_in_order(pg):
    for i in range(10):
        ev(pg, anon=f"f{i}")  # visit
    for i in range(6):
        ev(pg, "locality_select", anon=f"f{i}", area_path="g/a/bopal")
    for i in range(3):
        ev(pg, "project_open", anon=f"f{i}")
    for i in (0, 1):
        ev(pg, "lead_form_start", anon=f"f{i}")
    ev(pg, "lead_form_start", anon="skipper")  # never visited an area or project
    ev(pg, "project_open", anon="b", is_bot=True)
    assert reports.funnel(pg, 7, TODAY) == [
        {"stage": "visit", "visitors": 11},
        {"stage": "area", "visitors": 6},
        {"stage": "project", "visitors": 3},
        {"stage": "lead_form", "visitors": 2},
    ]


def test_cohorts_use_consented_visitors_only(pg):
    w0, w1 = date(2026, 11, 2), date(2026, 11, 10)  # Mondays 2 Nov and 9 Nov weeks
    for v in ("c1", "c2", "c3"):
        ev(pg, day=w0, visitor_hash=v.encode(), consent="granted")
    ev(pg, day=w1, visitor_hash=b"c1", consent="granted")  # c1 returns the next week
    ev(pg, day=w0, anon="nocons")  # no consent: invisible to cohorts
    got = reports.cohorts(pg, 8, TODAY)
    assert got == [{"cohort_week": "2026-11-02", "visitors": 3, "returned": {"1": 1}}]


def test_web_vitals_p75_per_page(pg):
    for v in (1000, 2000, 3000, 4000):
        ev(pg, "web_vital", page_path="/a", vital="LCP", metric=v)
    ev(pg, "web_vital", page_path="/a", vital="CLS", metric=0.05)
    ev(pg, "web_vital", page_path="/a", vital="LCP", metric=99999, is_bot=True)
    got = {(r["page"], r["vital"]): r for r in reports.vitals(pg, 7, TODAY)}
    assert got[("/a", "LCP")]["samples"] == 4 and got[("/a", "LCP")]["p75"] == 3250
    assert got[("/a", "CLS")]["p75"] == pytest.approx(0.05)


def area_ev(pg, area, anon, etype="page_view", **kw):
    ev(pg, etype, anon=anon, area_path=area, page_path="/" + area, **kw)


def test_locality_index_is_scaled_to_100_and_withholds_thin_areas(pg):
    for i in range(30):
        area_ev(pg, "g/a/bopal", f"b{i}")
    for i in range(20):
        area_ev(pg, "g/a/gota", f"g{i}")
    for i in range(3):
        area_ev(pg, "g/a/thin", f"t{i}", "save_area")
    area_ev(pg, "g/a/bots", "x", is_bot=True)
    got = {r["area"]: r for r in reports.locality_index(pg, 30, TODAY)}
    assert got["g/a/bopal"]["index"] == 100 and got["g/a/bopal"]["visitor_days"] == 30
    assert got["g/a/gota"]["index"] == round(100 * 20 / 30)
    thin = got["g/a/thin"]
    assert thin["insufficient_data"] and thin["index"] is None and thin["score"] is None
    assert "g/a/bots" not in got
    assert [r["area"] for r in reports.locality_index(pg, 30, TODAY)][-1] == "g/a/thin"


def test_one_visitor_cannot_move_the_index_by_more_than_one_visitor_day(pg):
    for i in range(20):
        area_ev(pg, "g/a/x", f"x{i}")  # X: 20 genuine visitor-days, score 20
    for i in range(25):
        area_ev(pg, "g/a/y", f"y{i}")
        area_ev(pg, "g/a/y", f"y{i}", "compare_add")  # Y: 25 genuine, strongest signal 4 each
    before = {r["area"]: r for r in reports.locality_index(pg, 30, TODAY)}
    for _ in range(334):  # 1,002 events from one visitor, across what would be many batches
        area_ev(pg, "g/a/x", "evil")
        area_ev(pg, "g/a/x", "evil", "compare_add")
        area_ev(pg, "g/a/x", "evil", "save_area")
    after = {r["area"]: r for r in reports.locality_index(pg, 30, TODAY)}
    assert after["g/a/x"]["visitor_days"] == before["g/a/x"]["visitor_days"] + 1
    assert after["g/a/x"]["score"] - before["g/a/x"]["score"] <= reports.INDEX_CAP
    assert after["g/a/y"] == before["g/a/y"]

    def order(m):
        return sorted(m, key=lambda a: -m[a]["score"])

    assert order(before) == order(after) == ["g/a/y", "g/a/x"]


def test_an_area_claimed_on_a_non_matching_path_is_ignored(pg):
    for i in range(25):
        ev(pg, anon=f"p{i}", area_path="g/a/real", page_path="/g/a/real/projects/p1")  # counts
        ev(pg, anon=f"q{i}", area_path="g/a/fake", page_path="/somewhere/else")  # ignored
        ev(pg, anon=f"r{i}", area_path="g/a/real", page_path="/g/a/realty-news")  # prefix trick
    got = {r["area"]: r for r in reports.locality_index(pg, 30, TODAY)}
    assert "g/a/fake" not in got and got["g/a/real"]["visitor_days"] == 25


def test_a_consented_id_seen_under_two_daily_ids_is_one_visitor_day(pg):
    for i in range(25):
        area_ev(pg, "g/a/z", f"z{i}")
    area_ev(pg, "g/a/z", "d1", visitor_hash=b"same", consent="granted")
    area_ev(pg, "g/a/z", "d2", visitor_hash=b"same", consent="granted")
    assert reports.locality_index(pg, 30, TODAY)[0]["visitor_days"] == 26


def test_dnt_aggregates_never_feed_the_index(pg):
    pg.execute("DELETE FROM analytics.dnt_hour")
    pg.execute(
        "INSERT INTO analytics.dnt_hour(hour, page_path, event_type, device, city, events) "
        "VALUES (now(), '/g/a/dnt', 'save_area', 'desktop', '', 500)"
    )
    assert reports.locality_index(pg, 30, TODAY) == []


# ---- maintenance -------------------------------------------------------------------------------


def partitions(pg):
    return {
        r[0]
        for r in pg.execute(
            "SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid "
            "WHERE i.inhparent='analytics.event'::regclass"
        )
    }


def test_maint_makes_partitions_rolls_up_and_logs_the_run(pg):
    ev(pg)
    stats = maint.run_once(pg, today=TODAY)
    assert {"event_y2026m11", "event_y2027m02"} <= partitions(pg)
    assert stats["rollup_rows"] > 0
    assert pg.execute(
        "SELECT ok FROM analytics.job_run WHERE job='analytics-maint'"
    ).fetchone() == (True,)
    assert maint.healthy(pg)


def test_raw_events_older_than_13_months_are_purged_but_rollups_stay(pg):
    old, fresh = date(2025, 9, 1), date(2026, 10, 1)  # 13 months before 2026-11-25 is 2025-10-25
    pg.execute("SELECT analytics.ensure_event_partitions(date '2025-09-01', 1)")
    ev(pg, day=old)
    ev(pg, day=fresh)
    rollup.run(pg, old)
    stats = maint.run_once(pg, today=TODAY)
    assert stats["events_purged"] == 1
    assert [r[0] for r in pg.execute("SELECT day FROM analytics.event")] == [fresh]
    assert (
        pg.execute("SELECT count(*) FROM analytics.rollup_day WHERE day=%s", (old,)).fetchone()[0]
        > 0
    )


def test_old_salts_are_deleted_so_a_day_id_cannot_be_recomputed(pg):
    pg.execute("DELETE FROM analytics.daily_salt")
    today = maint.today_ist()
    pg.execute("SELECT analytics.salt_for(%s)", (today,))
    pg.execute(
        "INSERT INTO analytics.daily_salt(day, salt) VALUES (%s, gen_random_bytes(32))",
        (today - timedelta(days=9),),
    )
    maint.run_once(pg, today=today)
    days = [r[0] for r in pg.execute("SELECT day FROM analytics.daily_salt")]
    assert today - timedelta(days=9) not in days and today in days


def test_a_failed_cycle_is_alertable(pg, caplog, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(maint.rollup, "run", boom)
    with pytest.raises(RuntimeError):
        maint.run_once(pg, today=TODAY)
    assert pg.execute("SELECT ok FROM analytics.job_run").fetchone() == (False,)
    sleeps = []
    caplog.set_level(logging.ERROR)

    class Conn:  # serve_forever opens a fresh connection per cycle
        def __enter__(self):
            return pg

        def __exit__(self, *a):
            return False

    def stop(s):
        sleeps.append(s)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        maint.serve_forever(lambda: Conn(), sleep=stop)
    assert "ALERT analytics_maint_failed" in caplog.text and sleeps[0] == maint.RETRY_S


def test_dnt_report_labels_events_not_visitors_and_hides_small_cells(pg):
    pg.execute("DELETE FROM analytics.dnt_hour")
    hour = datetime(2026, 11, 25, 10, tzinfo=UTC)
    for page, n in (("/big", 7), ("/edge", 5), ("/small", 4)):
        pg.execute(
            "INSERT INTO analytics.dnt_hour(hour, page_path, event_type, device, city, events) "
            "VALUES (%s, %s, 'page_view', 'desktop', 'Ahmedabad', %s)",
            (hour, page, n),
        )
    got = reports.dnt_events(pg, 7, TODAY)
    assert got["unit"] == "events (not visitors)" and got["min_cell"] == 5
    assert [(r["page"], r["events"]) for r in got["rows"]] == [("/big", 7), ("/edge", 5)]
    assert got["hidden_cells"] == 1
    assert "visitors" not in str(got["rows"])
