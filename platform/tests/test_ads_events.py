# ruff: noqa: F811
"""Plan 3 Task 3: measurement beacons, viewability, dedupe, bots, signed view tokens, rollup."""

from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform.ads import events, rollup, tokens
from atlas_platform.api.app import create_app
from tests.test_ads_model import ad, adb, advertiser, approve, new_hold, placement  # noqa: F401

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15 Safari/604.1"
PAGE = "gujarat/ahmedabad/bopal"
NOW = 1_800_000_000  # 2027-01-15 08:00 UTC, 13:30 IST
WIDE = "[2026-01-01,2030-01-01)"


_CONN: list = []


@pytest.fixture(autouse=True)
def _bind_connection(adb):
    """beacon() builds each body with a fresh hold, like a real GET would have created."""
    _CONN[:] = [adb]
    yield
    _CONN.clear()


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"now": NOW}
    monkeypatch.setattr(events, "now_epoch", lambda: state["now"])
    return state


@pytest.fixture
def pid(adb):
    """A live placement (approved, verified ad; active advertiser) on PAGE / strip."""
    a = ad(adb, advertiser(adb))
    approve(adb, a)
    return placement(adb, a, PAGE, "strip", WIDE)


@pytest.fixture
def client(adb):
    def factory():
        adb.execute("SET LOCAL ROLE atlas_public")
        try:
            yield adb
        finally:
            adb.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory))


def beacon(pid, *, page=PAGE, slot="strip", issued=NOW, token=None, hold=None, **kw):
    """A beacon body. Unless `hold` is given, a fresh hold for this view is created (an open or
    form start gets the hold state its predecessor would have left)."""
    event = kw.get("event", "impression")
    if hold is None:
        state = {"impression": "fresh", "open": "consumed", "form_start": "opened"}.get(event)
        hold = new_hold(_CONN[0], pid, session=kw.get("session_id", "sess-0001"), state=state)
    body = {
        "session_id": "sess-0001",
        "page": page,
        "slot": slot,
        "placement_id": pid,
        "issued_at": issued,
        "hold_id": hold,
        "view_token": token or tokens.sign(pid, page, slot, issued, hold),
        "event": "impression",
        "visible_ms": 1500,
        "visible_ratio": 0.8,
    }
    body.update(kw)
    return body


def post(client, body, ua=UA):
    return client.post("/api/v1/ads/events", json=body, headers={"user-agent": ua})


def count(conn, event="impression"):
    return conn.execute(
        "SELECT count(*) FROM ads.ad_event WHERE event_type=%s", (event,)
    ).fetchone()[0]


def counted(client, body):
    return post(client, body).json()["counted"]


def test_a_viewable_impression_is_counted(adb, client, pid):
    r = post(client, beacon(pid))
    assert r.status_code == 202 and r.json() == {"counted": True}
    assert count(adb) == 1


@pytest.mark.parametrize("image", [None, "/ad-assets/" + "ab12" * 16 + ".webp"])
def test_text_only_and_image_ads_count_exactly_alike(adb, client, image):
    a = ad(adb, advertiser(adb), image_url=image)
    approve(adb, a)
    p = placement(adb, a, PAGE, "strip", WIDE)
    assert counted(client, beacon(p)) is True
    assert counted(client, beacon(p)) is False  # same minute: once
    assert counted(client, beacon(p, event="open", visible_ms=None, visible_ratio=None)) is True
    assert count(adb) == 1 and count(adb, "open") == 1


@pytest.mark.parametrize(
    "extra",
    [{"visible_ms": 999}, {"visible_ratio": 0.49}, {"visible_ms": None}, {"visible_ratio": None}],
)
def test_an_unviewable_impression_is_not_counted(adb, client, pid, extra):
    r = post(client, beacon(pid, **extra))
    assert r.status_code == 202 and r.json()["counted"] is False
    assert count(adb) == 0


def test_ten_beacons_from_one_session_in_a_minute_count_once(adb, client, pid):
    results = [counted(client, beacon(pid)) for _ in range(10)]
    assert results.count(True) == 1 and count(adb) == 1


def test_same_beacon_a_minute_later_and_other_sessions_count_again(adb, client, pid, clock):
    post(client, beacon(pid))
    post(client, beacon(pid, session_id="sess-0002"))
    clock["now"] = NOW + 61
    post(client, beacon(pid))
    assert count(adb) == 3


def test_bot_user_agents_are_dropped(adb, client, pid):
    for ua in ("Googlebot/2.1 (+http://www.google.com/bot.html)", "python-requests/2.31", ""):
        assert post(client, beacon(pid), ua=ua).json()["counted"] is False
    assert count(adb) == 0


def test_only_public_event_types_are_accepted(adb, client, pid):
    assert post(client, beacon(pid, event="click_everything")).status_code == 422
    assert post(client, beacon(pid, event="lead_submitted")).status_code == 422
    for ev in ("open", "form_start"):
        assert counted(client, beacon(pid, event=ev, visible_ms=None, visible_ratio=None))
    assert count(adb, "open") == count(adb, "form_start") == 1
    assert count(adb, "lead_submitted") == 0


def test_malformed_beacons_are_rejected_before_the_database(client, pid):
    assert post(client, beacon(pid, session_id="x")).status_code == 422
    assert post(client, beacon(pid, page="a" * 300)).status_code == 422
    assert post(client, beacon(pid, visible_ratio=1.5)).status_code == 422
    assert post(client, beacon(pid, slot="sidebar")).status_code == 422


def test_beacon_never_errors_when_the_database_is_down(pid):
    def factory():
        raise psycopg.OperationalError("down")
        yield  # pragma: no cover

    r = post(TestClient(create_app(conn_factory=factory)), beacon(pid))
    assert r.status_code == 202 and r.json()["counted"] is False


# ---- (1) only a LIVE placement counts -------------------------------------------------------


def test_no_placement_for_that_id_is_not_counted(adb, client, pid):
    assert counted(client, beacon(pid + 1000, hold="a" * 32)) is False
    assert count(adb) == 0


def test_wrong_page_or_slot_is_not_counted(adb, client, pid):
    other = "gujarat/ahmedabad/satellite"
    assert counted(client, beacon(pid, page=other)) is False
    assert counted(client, beacon(pid, slot="band")) is False
    assert count(adb) == 0


def test_an_expired_or_future_placement_is_not_counted(adb, client, pid):
    adb.execute("UPDATE ads.placement SET during='[2026-01-01,2027-01-15)' WHERE id=%s", (pid,))
    assert counted(client, beacon(pid)) is False  # ended the IST day before
    adb.execute("UPDATE ads.placement SET during='[2027-01-16,2027-02-01)' WHERE id=%s", (pid,))
    assert counted(client, beacon(pid)) is False
    adb.execute("UPDATE ads.placement SET during='[2027-01-15,2027-01-16)' WHERE id=%s", (pid,))
    assert counted(client, beacon(pid)) is True  # IST today is inside the range


def test_a_paused_placement_is_not_counted(adb, client, pid):
    adb.execute("UPDATE ads.placement SET paused=true WHERE id=%s", (pid,))
    assert counted(client, beacon(pid)) is False
    assert count(adb) == 0


def test_a_suspended_advertiser_or_paused_ad_is_not_counted(adb, client, pid):
    adb.execute("UPDATE ads.advertiser SET status='suspended'")
    assert counted(client, beacon(pid)) is False
    adb.execute("UPDATE ads.advertiser SET status='active'")
    adb.execute("UPDATE ads.ad SET status='paused'")
    assert counted(client, beacon(pid)) is False
    assert count(adb) == 0


# ---- (3) signed view tokens -----------------------------------------------------------------


def test_a_forged_token_is_not_counted(adb, client, pid):
    h = new_hold(adb, pid)
    assert counted(client, beacon(pid, hold=h, token="0" * 64)) is False
    # a token for another placement, page, slot, time or hold does not transfer
    sign = tokens.sign
    for bad in (
        sign(pid + 1, PAGE, "strip", NOW, h),
        sign(pid, "other/page", "strip", NOW, h),
        sign(pid, PAGE, "band", NOW, h),
        sign(pid, PAGE, "strip", NOW - 60, h),
        sign(pid, PAGE, "strip", NOW, new_hold(adb, pid)),  # another view's hold
    ):
        assert counted(client, beacon(pid, hold=h, token=bad)) is False
    assert count(adb) == 0
    assert counted(client, beacon(pid, hold=h)) is True  # the genuine pair still works


def test_a_forged_hold_id_fails_the_hmac(adb, client, pid):
    real = new_hold(adb, pid)
    token = tokens.sign(pid, PAGE, "strip", NOW, real)
    forged = "f" * 32
    assert counted(client, beacon(pid, hold=forged, token=token)) is False  # token not for it
    assert counted(client, beacon(pid, hold=forged)) is False  # right HMAC, but no such hold
    assert count(adb) == 0


def test_an_expired_token_is_not_counted_and_a_fresh_one_is(adb, client, pid, clock):
    body = beacon(pid)
    clock["now"] = NOW + tokens.TTL_S  # exactly at expiry is still valid
    assert counted(client, body) is True
    clock["now"] = NOW + tokens.TTL_S + 61  # next minute, past expiry
    assert counted(client, body) is False
    assert count(adb) == 1


def test_a_token_from_the_future_is_not_counted(adb, client, pid):
    future = NOW + 3600
    assert counted(client, beacon(pid, issued=future)) is False


def test_a_missing_token_key_counts_nothing_and_does_not_error(adb, client, pid, monkeypatch):
    monkeypatch.delenv("ATLAS_AD_TOKEN_KEY")
    r = post(client, beacon(pid, token="a" * 64))
    assert r.status_code == 202 and r.json()["counted"] is False


def test_the_token_is_stored_with_the_event(adb, client, pid):
    body = beacon(pid)
    post(client, body)
    stored = adb.execute("SELECT view_token, placement_id FROM ads.ad_event").fetchone()
    assert stored == (body["view_token"], pid)


# ---- (2) leads only come from the trusted server path ---------------------------------------


def test_a_public_post_cannot_raise_the_rollup_lead_count(adb, client, pid):
    for ev in ("lead_submitted", "LEAD_SUBMITTED"):
        assert post(client, beacon(pid, event=ev)).status_code == 422
    rollup.rollup_day(adb, date(2027, 1, 15))
    assert adb.execute("SELECT coalesce(sum(leads), 0) FROM ads.ad_daily_rollup").fetchone()[0] == 0


def test_record_verified_lead_counts_once_per_lead_and_feeds_the_rollup(adb, pid):
    assert events.record_verified_lead(adb, pid, 77, now=NOW) is True
    assert events.record_verified_lead(adb, pid, 77, now=NOW) is False  # same lead: once
    assert events.record_verified_lead(adb, pid, 78, now=NOW) is True
    rollup.rollup_day(adb, date(2027, 1, 15))
    assert adb.execute("SELECT sum(leads) FROM ads.ad_daily_rollup").fetchone()[0] == 2


def test_record_verified_lead_for_an_unknown_placement_is_false(adb, pid):
    assert events.record_verified_lead(adb, pid + 1000, 5, now=NOW) is False


def test_the_public_role_cannot_call_record_verified_lead(adb, pid):
    adb.execute("SET LOCAL ROLE atlas_public")
    try:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), adb.transaction():
            adb.execute("SELECT ads.record_verified_lead(%s, 1)", (pid,))
    finally:
        adb.execute("RESET ROLE")


def test_public_role_can_call_record_event_but_not_touch_the_tables(adb, pid):
    adb.execute("SET LOCAL ROLE atlas_public")
    try:
        for stmt in (
            "SELECT count(*) FROM ads.ad_event",
            "INSERT INTO ads.ad_event (session_id) VALUES ('x')",
            "SELECT count(*) FROM ads.ad",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), adb.transaction():
                adb.execute(stmt)
    finally:
        adb.execute("RESET ROLE")


def test_real_read_only_pool_connection_can_write_a_beacon(migrated, public_login_dsn):
    """The production path: autocommit, default_transaction_read_only=on, login role.

    Committed rows are needed (a second connection must see the ad), so this test cleans up itself.
    """
    with psycopg.connect(migrated, autocommit=True) as owner:
        adv = owner.execute(
            "INSERT INTO ads.advertiser (name, kind) VALUES ('RO test', 'broker') RETURNING id"
        ).fetchone()[0]
        a = owner.execute(
            "INSERT INTO ads.ad (advertiser_id, kind, slot, headline, cta_url, rera_agent_no,"
            " agent_verified_at, status) VALUES (%s,'broker','strip','h','https://e.com/x',"
            "'A/1', now(), 'approved') RETURNING id",
            (adv,),
        ).fetchone()[0]
        p = owner.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,'ro/page',"
            "'strip', %s::daterange) RETURNING id",
            (a, WIDE),
        ).fetchone()[0]
        hold = owner.execute(
            "INSERT INTO ads.serve_hold (placement_id, ad_id, session_id, day, expires_at)"
            " VALUES (%s, %s, 'sess-0001', CURRENT_DATE, now() + interval '2 minutes')"
            " RETURNING id",
            (p, a),
        ).fetchone()[0]
        try:
            with psycopg.connect(
                public_login_dsn, autocommit=True, options="-c default_transaction_read_only=on"
            ) as conn:
                b = events.Beacon(**beacon(p, page="ro/page", hold=hold))
                assert events.record(conn, b, now=NOW) is True
                with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
                    conn.execute("CREATE TEMP TABLE leak (x int)")  # read-only is restored
            n = owner.execute("SELECT count(*) FROM ads.ad_event WHERE ad_id=%s", (a,))
            assert n.fetchone()[0] == 1
        finally:
            owner.execute("DELETE FROM ads.ad_event WHERE ad_id=%s", (a,))
            owner.execute("DELETE FROM ads.serve_hold WHERE placement_id=%s", (p,))
            owner.execute("DELETE FROM ads.session_served WHERE ad_id=%s", (a,))
            owner.execute("DELETE FROM ads.placement WHERE id=%s", (p,))
            owner.execute("DELETE FROM ads.ad_approval_log WHERE ad_id=%s", (a,))
            owner.execute("DELETE FROM ads.ad WHERE id=%s", (a,))
            owner.execute("DELETE FROM ads.advertiser WHERE id=%s", (adv,))


# ---- rollup ---------------------------------------------------------------------------------


def rec(conn, pid, **kw):
    now = kw.pop("now", NOW)
    return events.record(conn, events.Beacon(**beacon(pid, issued=now, **kw)), now=now)


def test_rollup_matches_raw_events_and_is_idempotent(adb, pid):
    other_ad = ad(adb, advertiser(adb, name="Other"), slot="band")
    approve(adb, other_ad)
    other = placement(adb, other_ad, PAGE, "band", WIDE)
    for i in range(3):  # three sessions each see + open the ad; one starts a form
        s = f"sess-{i:04d}"
        rec(adb, pid, session_id=s)
        rec(adb, pid, session_id=s, event="open", visible_ms=None, visible_ratio=None)
    rec(adb, pid, event="form_start", visible_ms=None, visible_ratio=None)
    events.record_verified_lead(adb, pid, 1, now=NOW)
    rec(adb, other, slot="band")
    rec(adb, other, slot="band", now=NOW + 86400)  # next IST day
    n = rollup.rollup_day(adb, date(2027, 1, 15))
    again = rollup.rollup_day(adb, date(2027, 1, 15))
    rows = adb.execute(
        "SELECT slot, impressions, opens, form_starts, leads FROM ads.ad_daily_rollup "
        "WHERE day='2027-01-15' ORDER BY ad_id"
    ).fetchall()
    assert rows == [("strip", 3, 3, 1, 1), ("band", 1, 0, 0, 0)]
    assert n == again == 2


def test_rollup_day_uses_the_ist_calendar_day(adb, pid):
    rec(adb, pid, now=NOW + 11 * 3600)  # 19:00 UTC is 00:30 IST on the 16th
    rollup.rollup_day(adb, date(2027, 1, 16))
    assert adb.execute("SELECT sum(impressions) FROM ads.ad_daily_rollup").fetchone()[0] == 1


def test_rollup_is_labelled_client_reported_viewability(adb, pid):
    rec(adb, pid)
    rollup.rollup_day(adb, date(2027, 1, 15))
    rows = rollup.funnel(adb, date(2027, 1, 15))
    assert rows and all(r["pilot_client_reported_viewability"] is True for r in rows)
    assert rows[0]["impressions"] == 1


def test_rollup_has_an_index_on_the_bucket_for_range_scans(adb):
    idx = adb.execute(
        "SELECT count(*) FROM pg_indexes WHERE schemaname='ads' AND tablename='ad_event' "
        "AND indexdef ILIKE '%(minute_bucket, ad_id%'"
    ).fetchone()[0]
    assert idx == 1


# ---- Codex: a beacon must belong to a real, unconsumed, unexpired view ----------------------


def test_twenty_replays_of_one_token_with_different_session_ids_count_exactly_once(
    adb, client, pid
):
    h = new_hold(adb, pid)
    token = tokens.sign(pid, PAGE, "strip", NOW, h)
    results = [
        counted(client, beacon(pid, hold=h, token=token, session_id=f"forged-sess-{i:03d}"))
        for i in range(20)
    ]
    assert results.count(True) == 1 and count(adb) == 1


def test_a_missing_expired_or_consumed_hold_counts_nothing(adb, client, pid):
    assert counted(client, beacon(pid, hold="a" * 32)) is False  # no such hold
    expired = new_hold(adb, pid, ttl_s=-5)
    assert counted(client, beacon(pid, hold=expired)) is False
    used = new_hold(adb, pid, state="consumed")
    assert counted(client, beacon(pid, hold=used)) is False  # already counted once
    other = adb.execute("SELECT id FROM ads.placement WHERE id <> %s LIMIT 1", (pid,)).fetchone()
    assert other is None or counted(client, beacon(pid, hold=new_hold(adb, other[0]))) is False
    assert count(adb) == 0
    # none of the refusals used the hold up: the fresh one still counts exactly once
    fresh = new_hold(adb, pid)
    assert counted(client, beacon(pid, hold=fresh)) is True
    assert counted(client, beacon(pid, hold=fresh, session_id="sess-0002")) is False


def test_open_and_form_start_follow_the_view_once_each_in_order(adb, client, pid):
    h = new_hold(adb, pid)
    plain = {"visible_ms": None, "visible_ratio": None}
    assert counted(client, beacon(pid, hold=h, event="open", **plain)) is False  # no view yet
    assert counted(client, beacon(pid, hold=h)) is True  # the impression
    assert counted(client, beacon(pid, hold=h, event="form_start", **plain)) is False  # no open yet
    assert counted(client, beacon(pid, hold=h, event="open", **plain)) is True
    assert (
        counted(client, beacon(pid, hold=h, event="open", session_id="sess-0002", **plain)) is False
    )
    assert counted(client, beacon(pid, hold=h, event="form_start", **plain)) is True
    assert (
        counted(client, beacon(pid, hold=h, event="form_start", session_id="sess-0003", **plain))
        is False
    )
    assert (count(adb), count(adb, "open"), count(adb, "form_start")) == (1, 1, 1)


def test_an_event_that_is_not_stored_leaves_the_hold_usable(adb, client, pid):
    adb.execute("UPDATE ads.placement SET paused=true WHERE id=%s", (pid,))
    h = new_hold(adb, pid)
    assert counted(client, beacon(pid, hold=h)) is False
    adb.execute("UPDATE ads.placement SET paused=false WHERE id=%s", (pid,))
    assert counted(client, beacon(pid, hold=h)) is True  # the failed attempt did not burn it
