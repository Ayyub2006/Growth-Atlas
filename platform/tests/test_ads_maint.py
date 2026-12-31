# ruff: noqa: F811, F401
"""Plan 3 A8: the scheduled job (partitions, daily rollup, purge) and its alerting."""

import logging
from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta

import pytest

from atlas_platform.ads import events, maint, rollup
from tests.test_ads_events import _CONN, PAGE, WIDE, beacon
from tests.test_ads_model import ad, adb, advertiser, approve, placement

IST = timedelta(hours=5, minutes=30)


@pytest.fixture(autouse=True)
def _bind_connection(adb):
    _CONN[:] = [adb]
    yield
    _CONN.clear()


def epoch_of(day: date, hour_ist: int = 12) -> int:
    ist = datetime(day.year, day.month, day.day, hour_ist)
    return int((ist - IST).replace(tzinfo=UTC).timestamp())


def partitions(conn):
    rows = conn.execute(
        "SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid "
        "WHERE i.inhparent='ads.ad_event'::regclass"
    ).fetchall()
    return {r[0] for r in rows}


def test_run_once_creates_the_next_months_partitions_and_is_idempotent(adb):
    today = date(2029, 3, 10)
    first = maint.run_once(adb, today=today)
    assert {"ad_event_y2029m03", "ad_event_y2029m06"} <= partitions(adb)
    assert first["partitions_created"] == maint.PARTITION_MONTHS_AHEAD + 1
    assert maint.run_once(adb, today=today)["partitions_created"] == 0


def test_run_once_rolls_up_yesterday_and_today_in_ist(adb):
    a = ad(adb, advertiser(adb))
    approve(adb, a)
    pid = placement(adb, a, PAGE, "strip", WIDE)
    today = date(2027, 1, 15)
    for day in (today - timedelta(days=1), today):
        t = epoch_of(day)
        events.record(adb, events.Beacon(**beacon(pid, issued=t)), now=t)
    stats = maint.run_once(adb, today=today)
    assert stats["rollup_rows"] == 2
    days = adb.execute("SELECT day FROM ads.ad_daily_rollup ORDER BY day").fetchall()
    assert days == [(today - timedelta(days=1),), (today,)]


def test_run_once_purges_session_counters_older_than_two_days(adb):
    a = ad(adb, advertiser(adb))
    for d, sid in ((date(2027, 1, 12), "sess-0001"), (date(2027, 1, 13), "sess-0002"),
                   (date(2027, 1, 15), "sess-0003")):  # fmt: skip
        adb.execute(
            "INSERT INTO ads.session_served (day, session_id, ad_id, n) VALUES (%s,%s,%s,1)",
            (d, sid, a),
        )
    stats = maint.run_once(adb, today=date(2027, 1, 15))
    left = [r[0] for r in adb.execute("SELECT session_id FROM ads.session_served ORDER BY 1")]
    assert left == ["sess-0002", "sess-0003"] and stats["sessions_purged"] == 1


def test_every_run_is_recorded_ok_or_failed(adb, monkeypatch):
    maint.run_once(adb, today=date(2027, 1, 15))
    row = adb.execute("SELECT job, ok, detail->>'rollup_rows' FROM ads.job_run").fetchone()
    assert row == ("ads-maint", True, "0")

    def boom(*a, **k):
        raise RuntimeError("rollup exploded")

    monkeypatch.setattr(rollup, "rollup_day", boom)
    with pytest.raises(RuntimeError, match="exploded"):
        maint.run_once(adb, today=date(2027, 1, 16))
    last = adb.execute("SELECT ok, detail->>'error' FROM ads.job_run ORDER BY id DESC LIMIT 1")
    assert last.fetchone() == (False, "RuntimeError: rollup exploded")


def test_health_needs_a_recent_successful_run(adb):
    now = datetime(2027, 1, 15, 12, tzinfo=UTC)
    assert maint.healthy(adb, now=now) is False  # never ran
    adb.execute(
        "INSERT INTO ads.job_run (job, ok, finished_at, detail) VALUES ('ads-maint', true, %s, '{}')",
        (now - timedelta(minutes=90),),
    )
    assert maint.healthy(adb, now=now) is True
    assert maint.healthy(adb, now=now + timedelta(hours=1)) is False  # 150 min since the last ok
    adb.execute(
        "INSERT INTO ads.job_run (job, ok, finished_at, detail) VALUES ('ads-maint', false, %s, '{}')",
        (now,),
    )
    assert maint.healthy(adb, now=now) is True  # one failure does not hide a recent success


def test_the_loop_logs_an_alert_on_failure_and_keeps_going(adb, caplog, monkeypatch):
    runs = []

    def flaky(conn, today=None):
        runs.append(1)
        if len(runs) == 1:
            raise RuntimeError("db hiccup")
        return {}

    monkeypatch.setattr(maint, "run_once", flaky)
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) >= 2:
            raise KeyboardInterrupt

    with caplog.at_level(logging.INFO), pytest.raises(KeyboardInterrupt):
        maint.serve_forever(
            lambda: nullcontext(adb), interval_s=3600, retry_s=300, sleep=fake_sleep
        )
    alerts = [r for r in caplog.records if "ALERT ads_maint_failed" in r.getMessage()]
    assert len(alerts) == 1 and "db hiccup" in alerts[0].getMessage()
    assert sleeps == [300, 3600]  # retry soon after a failure, then the normal interval


def test_every_cycle_closes_its_connection_even_when_it_fails(migrated, monkeypatch):
    import psycopg

    app_name = "ads-maint-leak-test"

    def open_connections():
        with psycopg.connect(migrated, autocommit=True) as watcher:
            return watcher.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE application_name = %s", (app_name,)
            ).fetchone()[0]

    calls = []

    def cycle(conn, today=None):
        calls.append(1)
        conn.execute("SELECT 1")  # the connection is really used
        if len(calls) == 4:
            raise RuntimeError("fourth cycle fails")
        return {}

    monkeypatch.setattr(maint, "run_once", cycle)
    sleeps = []

    def stop_after_four(s):
        sleeps.append(s)
        if len(sleeps) == 4:
            raise KeyboardInterrupt

    before = open_connections()
    with pytest.raises(KeyboardInterrupt):
        maint.serve_forever(
            lambda: psycopg.connect(migrated, autocommit=True, application_name=app_name),
            interval_s=3600,
            retry_s=300,
            sleep=stop_after_four,
        )
    assert len(calls) == 4 and sleeps == [3600, 3600, 3600, 300]  # 3 ok, then a retry backoff
    assert open_connections() == before == 0
