# ruff: noqa: F811, F401
"""Admin pilot tools (Plan 3 Task 6): onboarding, approval gates, booking holds, launch gate."""

import hashlib
import threading
from datetime import date, timedelta

import psycopg
import pytest

from atlas_platform.ads import booking, launch_gate, onboard
from tests.portal_support import bopal_published, monday, su, wipe
from tests.test_ads_model import ad, adb, advertiser, approve, sp
from tests.test_ads_qr import blank_png, project_ad_with_qr, qr_png

PAGE = "gujarat/ahmedabad/bopal"


def publish_page(conn, page: str) -> None:
    """A published locality route: the state/city/locality area rows whose slugs spell `page`."""
    state, city, loc = (part.replace("-", " ").title() for part in page.split("/"))
    conn.execute("INSERT INTO area(level,name) VALUES ('country','India') ON CONFLICT DO NOTHING")
    ids = {}
    for level, name, parent in (
        ("state", state, "country"),
        ("city", city, "state"),
        ("locality", loc, "city"),
    ):
        ids[level] = conn.execute(
            "INSERT INTO area(level,name,parent_id) VALUES (%s,%s,%s) "
            "ON CONFLICT (level,parent_id,name) DO UPDATE SET name=EXCLUDED.name RETURNING id",
            (
                level,
                name,
                ids.get(parent)
                or conn.execute("SELECT id FROM area WHERE level='country'").fetchone()[0],
            ),
        ).fetchone()[0]


def sp(conn):
    """A savepoint, so one expected failure does not abort the test's transaction."""
    return conn.transaction()


@pytest.fixture(autouse=True)
def _bopal_is_published(request):
    # tests using the committed `bopal_published` fixture must not also hold an uncommitted copy of the same area rows
    if "bopal_published" not in request.fixturenames:
        publish_page(request.getfixturevalue("adb"), PAGE)


def submitted_broker(conn, adv=None, slot="strip", **kw):
    adv = adv or advertiser(conn, "broker", "Acme Brokers")
    return ad(conn, adv, kind="broker", slot=slot, status="submitted", **kw)


# -- onboarding -----------------------------------------------------------------------------------


def test_onboarding_creates_the_advertiser_and_a_single_use_invite(pg):
    adv_id, token = onboard.onboard_advertiser(
        pg, name="Sky Builders", kind="project", email="Owner@Sky.example", actor="alice"
    )
    row = pg.execute(
        "SELECT name, kind, status FROM ads.advertiser WHERE id=%s", (adv_id,)
    ).fetchone()
    assert row == ("Sky Builders", "project", "active")
    user = pg.execute(
        "SELECT email, role, pw_hash, invite_hash, invite_expires > now() FROM ads.advertiser_user"
        " WHERE advertiser_id=%s",
        (adv_id,),
    ).fetchone()
    assert user[0] == "owner@sky.example" and user[1] == "owner" and user[2] is None
    assert bytes(user[3]) == hashlib.sha256(token.encode()).digest() and user[4]
    assert len(token) >= 32  # unguessable; only the hash is stored
    assert (
        pg.execute("SELECT portal.invite_peek(%s)", (token,)).fetchone()[0] == "owner@sky.example"
    )
    logged = pg.execute(
        "SELECT action, actor FROM ads.audit_log WHERE scope='advertiser' AND target_id=%s",
        (adv_id,),
    ).fetchall()
    assert logged == [("onboard", "alice")]


def test_onboarding_refuses_a_duplicate_login_email_and_bad_input(pg):
    onboard.onboard_advertiser(pg, name="One", kind="broker", email="a@x.example", actor="alice")
    with pytest.raises(onboard.OnboardError, match="already"), sp(pg):
        onboard.onboard_advertiser(
            pg, name="Two", kind="broker", email="A@x.example", actor="alice"
        )
    with pytest.raises(onboard.OnboardError), sp(pg):
        onboard.onboard_advertiser(
            pg, name="Three", kind="agency", email="c@x.example", actor="alice"
        )
    with pytest.raises(onboard.OnboardError), sp(pg):
        onboard.onboard_advertiser(
            pg, name="Four", kind="broker", email="not-an-email", actor="alice"
        )


# -- approval is blocked unless verification passes -----------------------------------------------


def test_broker_ad_cannot_be_approved_until_the_agent_number_is_verified(adb):
    a = submitted_broker(adb)
    with pytest.raises(onboard.ApprovalBlocked, match="not verified"):
        onboard.approve_creative(adb, a, actor="alice")
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "submitted"
    onboard.verify_agent(adb, a, actor="alice")
    onboard.approve_creative(adb, a, actor="alice")
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "approved"
    assert (
        adb.execute(
            "SELECT actor FROM ads.ad_approval_log WHERE to_status='approved' AND ad_id=%s", (a,)
        ).fetchone()[0]
        == "alice"
    )


def test_project_ad_with_an_unknown_rera_number_is_blocked(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, qr_png("PR/GJ/999999"), rera="PR/GJ/999999")
    adb.execute("UPDATE ads.ad SET status='submitted' WHERE id=%s", (a,))
    with pytest.raises(onboard.ApprovalBlocked, match="not verified|RERA"):
        onboard.approve_creative(adb, a, actor="alice", asset_dir=tmp_path)
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "submitted"


@pytest.mark.parametrize("image", [lambda: blank_png(), lambda: qr_png("PR/GJ/2")])
def test_project_ad_with_an_unreadable_or_mismatched_qr_is_blocked(adb, tmp_path, image):
    a = project_ad_with_qr(adb, tmp_path, image())
    adb.execute("UPDATE ads.ad SET status='submitted' WHERE id=%s", (a,))
    with pytest.raises(onboard.ApprovalBlocked, match="QR"):
        onboard.approve_creative(adb, a, actor="alice", asset_dir=tmp_path)
    assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "submitted"


def test_project_ad_with_a_matching_qr_and_known_rera_is_approved_and_logged(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, qr_png("PR/GJ/1"))
    adb.execute("UPDATE ads.ad SET status='submitted' WHERE id=%s", (a,))
    onboard.approve_creative(adb, a, actor="alice", asset_dir=tmp_path)
    row = adb.execute(
        "SELECT to_status, actor, detail->>'rera_qr_decoded' FROM ads.ad_approval_log WHERE ad_id=%s AND to_status='approved'",
        (a,),
    ).fetchone()
    assert row == ("approved", "alice", "PR/GJ/1")


def test_only_submitted_ads_can_be_approved_and_policy_still_applies(adb):
    draft = ad(adb, advertiser(adb, "broker", "B1"), kind="broker", status="draft")
    onboard.verify_agent(adb, draft, actor="alice")
    with pytest.raises(onboard.ApprovalBlocked, match="submitted"):
        onboard.approve_creative(adb, draft, actor="alice")
    bad = submitted_broker(adb, headline="Guaranteed returns for all")
    onboard.verify_agent(adb, bad, actor="alice")
    with pytest.raises(onboard.ApprovalBlocked, match="policy"):
        onboard.approve_creative(adb, bad, actor="alice")


def test_reject_records_a_reason_and_needs_one(adb):
    a = submitted_broker(adb)
    with pytest.raises(onboard.ApprovalBlocked, match="reason"):
        onboard.reject_creative(adb, a, actor="alice", reason="  ")
    onboard.reject_creative(adb, a, actor="alice", reason="Headline is vague")
    assert adb.execute("SELECT status, reject_reason FROM ads.ad WHERE id=%s", (a,)).fetchone() == (
        "rejected",
        "Headline is vague",
    )


def test_queue_lists_submitted_ads_with_their_verification_state(adb):
    a = submitted_broker(adb)
    rows = onboard.queue(adb)
    assert [r["ad_id"] for r in rows] == [a] and rows[0]["verified"] is False
    onboard.verify_agent(adb, a, actor="alice")
    assert onboard.queue(adb)[0]["verified"] is True


# -- booking holds ---------------------------------------------------------------------------------


def approved_broker(conn, slot="feature", name="B"):
    a = ad(conn, advertiser(conn, "broker", name), kind="broker", slot=slot)
    conn.execute("UPDATE ads.ad SET agent_verified_at=now(), status='approved' WHERE id=%s", (a,))
    return a


def test_booking_creates_a_sponsorship_line_item_and_one_placement(adb):
    a = approved_broker(adb)
    start = monday(2)
    pid = booking.book(adb, a, PAGE, 0, start, weeks=2, holder="alice")
    row = adb.execute(
        "SELECT page_path, slot, lane, lower(during), upper(during), line_item_id FROM ads.placement WHERE id=%s",
        (pid,),
    ).fetchone()
    assert row[:5] == (PAGE, "feature", 0, start, start + timedelta(weeks=2))
    prio = adb.execute(
        "SELECT priority, flight = daterange(%s,%s) FROM ads.line_item WHERE id=%s",
        (start, start + timedelta(weeks=2), row[5]),
    ).fetchone()
    assert prio == ("sponsorship", True)
    assert adb.execute("SELECT count(*) FROM ads.booking_hold").fetchone()[0] == 0  # holds consumed


def test_the_same_guaranteed_week_cannot_be_booked_twice(adb):
    a, b = approved_broker(adb, name="B1"), approved_broker(adb, name="B2")
    start = monday(2)
    booking.book(adb, a, PAGE, 0, start, weeks=1, holder="alice")
    with pytest.raises(booking.BookingConflict), sp(adb):
        booking.book(adb, b, PAGE, 0, start, weeks=1, holder="bob")
    with pytest.raises(booking.BookingConflict), sp(adb):  # an overlapping multi-week booking too
        booking.book(adb, b, PAGE, 0, start - timedelta(weeks=1), weeks=2, holder="bob")
    booking.book(
        adb, b, PAGE, 0, start + timedelta(weeks=1), weeks=1, holder="bob"
    )  # next week is free
    booking.book(adb, b, PAGE, 1, start, weeks=1, holder="bob")  # another lane is free


def test_a_failed_multi_week_booking_leaves_no_partial_holds(adb):
    a, b = approved_broker(adb, name="B1"), approved_broker(adb, name="B2")
    start = monday(2)
    booking.book(adb, a, PAGE, 0, start + timedelta(weeks=1), weeks=1, holder="alice")
    with pytest.raises(booking.BookingConflict), sp(adb):
        booking.book(adb, b, PAGE, 0, start, weeks=3, holder="bob")
    assert adb.execute("SELECT count(*) FROM ads.booking_hold").fetchone()[0] == 0
    assert adb.execute("SELECT count(*) FROM ads.placement").fetchone()[0] == 1


def test_a_hold_blocks_others_until_it_expires(adb):
    start = monday(2)
    assert booking.take_hold(adb, PAGE, "feature", 0, start, "alice") is True
    assert booking.take_hold(adb, PAGE, "feature", 0, start, "alice") is True  # renewing your own
    assert booking.take_hold(adb, PAGE, "feature", 0, start, "bob") is False
    adb.execute("UPDATE ads.booking_hold SET expires_at = now() - interval '1 second'")
    assert booking.take_hold(adb, PAGE, "feature", 0, start, "bob") is True  # expiry frees the week


def test_a_hold_lasts_ten_minutes(adb):
    start = monday(2)
    booking.take_hold(adb, PAGE, "feature", 0, start, "alice")
    secs = adb.execute(
        "SELECT extract(epoch FROM expires_at - now()) FROM ads.booking_hold"
    ).fetchone()[0]
    assert 590 <= secs <= 601


def test_someone_elses_live_hold_blocks_a_booking(adb):
    a = approved_broker(adb)
    start = monday(2)
    booking.take_hold(adb, PAGE, "feature", 0, start, "alice")
    with pytest.raises(booking.BookingConflict), sp(adb):
        booking.book(adb, a, PAGE, 0, start, weeks=1, holder="bob")
    booking.book(adb, a, PAGE, 0, start, weeks=1, holder="alice")  # the holder can convert it


def test_a_taken_week_refuses_a_hold(adb):
    a = approved_broker(adb)
    start = monday(2)
    booking.book(adb, a, PAGE, 0, start, weeks=1, holder="alice")
    assert booking.take_hold(adb, PAGE, "feature", 0, start, "bob") is False


def test_booking_input_rules(adb):
    a = approved_broker(adb)
    with pytest.raises(booking.BookingError, match="Monday"), sp(adb):
        booking.book(adb, a, PAGE, 0, monday(2) + timedelta(days=1), weeks=1, holder="alice")
    with pytest.raises(booking.BookingError, match="weeks"), sp(adb):
        booking.book(adb, a, PAGE, 0, monday(2), weeks=0, holder="alice")
    with pytest.raises(booking.BookingError, match="weeks"), sp(adb):
        booking.book(adb, a, PAGE, 0, monday(2), weeks=27, holder="alice")
    draft = ad(adb, advertiser(adb, "broker", "Zed"), kind="broker")
    with pytest.raises(booking.BookingError, match="approved"), sp(adb):
        booking.book(adb, draft, PAGE, 0, monday(2), weeks=1, holder="alice")
    with pytest.raises(booking.BookingError, match="page"), sp(adb):
        booking.book(adb, a, "Not A Page", 0, monday(2), weeks=1, holder="alice")


def _race(dsn, n, work):
    """Run `work(conn, i)` on n threads at once, each on its own committed connection."""
    results, barrier = [None] * n, threading.Barrier(n)

    def run(i):
        with psycopg.connect(dsn, autocommit=True) as conn:
            barrier.wait()
            try:
                results[i] = work(conn, i)
            except Exception as exc:  # noqa: BLE001 - a lost race is an answer, not a crash
                results[i] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results


def test_fifty_buyers_one_guaranteed_week_exactly_one_wins(su, wipe, bopal_published):
    advs = [
        su.execute(
            "INSERT INTO ads.advertiser (name, kind) VALUES (%s,'broker') RETURNING id",
            (f"Racer {i}",),
        ).fetchone()[0]
        for i in range(50)
    ]
    ads = [
        su.execute(
            "INSERT INTO ads.ad (advertiser_id, kind, slot, headline, cta_url, rera_agent_no,"
            " agent_verified_at, status) VALUES (%s,'broker','feature','h','https://e.example/x','A/1', now(),'approved') RETURNING id",
            (adv,),
        ).fetchone()[0]
        for adv in advs
    ]
    start = monday(3)
    out = _race(
        wipe, 50, lambda c, i: booking.book(c, ads[i], PAGE, 0, start, weeks=1, holder=f"buyer{i}")
    )
    wins = [r for r in out if isinstance(r, int)]
    losses = [r for r in out if isinstance(r, booking.BookingConflict)]
    assert len(wins) == 1 and len(losses) == 49, [
        type(r).__name__ for r in out if not isinstance(r, (int, booking.BookingConflict))
    ]
    assert su.execute("SELECT count(*) FROM ads.placement").fetchone()[0] == 1
    assert (
        su.execute("SELECT count(*) FROM ads.booking_hold").fetchone()[0] == 0
    )  # no oversell, no leaked holds


def test_fifty_parallel_hold_attempts_give_exactly_one_hold(su, wipe):
    start = monday(3)
    out = _race(wipe, 50, lambda c, i: booking.take_hold(c, PAGE, "band", 0, start, f"buyer{i}"))
    assert out.count(True) == 1 and out.count(False) == 49
    assert su.execute("SELECT count(*) FROM ads.booking_hold").fetchone()[0] == 1


# -- launch gate ------------------------------------------------------------------------------------


def test_a_placement_is_live_on_the_ist_day_even_when_the_database_session_is_utc(adb):
    """The IST day starts at 18:30 UTC. current_date on a UTC session would still be the previous day for 5.5 hours."""
    from datetime import UTC, datetime

    adb.execute("SET TIME ZONE 'UTC'")
    a = approved_broker(adb, slot="strip", name="Boundary")
    adb.execute(
        "INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,'gujarat/ahmedabad/b','strip',"
        " '[2027-01-15,2027-01-16)'::daterange)",
        (a,),
    )
    publish_page(adb, "gujarat/ahmedabad/b")

    def live(at):
        return {c["id"]: c for c in launch_gate.checks(adb, at=at)}["pilot_advertisers"]["value"]

    assert live(datetime(2027, 1, 14, 18, 29, tzinfo=UTC)) == 0  # 23:59 IST on the 14th
    assert (
        live(datetime(2027, 1, 14, 18, 30, tzinfo=UTC)) == 1
    )  # 00:00 IST on the 15th: the placement starts
    assert (
        live(datetime(2027, 1, 14, 19, 0, tzinfo=UTC)) == 1
    )  # 00:30 IST: current_date (UTC) would say the 14th
    assert (
        live(datetime(2027, 1, 15, 18, 29, tzinfo=UTC)) == 1
    )  # 23:59 IST on the 15th: its last minute
    assert (
        live(datetime(2027, 1, 15, 18, 30, tzinfo=UTC)) == 0
    )  # 00:00 IST on the 16th: it has ended


def test_the_gate_script_and_the_python_gate_use_the_same_ist_day_expression():
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "deploy" / "launch_check.sh"
    if not script.exists():  # a platform-only checkout (the isolated test runner) has no deploy/
        pytest.skip("deploy/launch_check.sh is not in this checkout")
    text = script.read_text()
    assert "current_date" not in text
    assert "(now() AT TIME ZONE 'Asia/Kolkata')::date" in text
    assert "AT TIME ZONE 'Asia/Kolkata')::date" in launch_gate.IST_TODAY


def test_a_booking_must_name_a_published_locality_page(adb):
    a = approved_broker(adb, slot="strip", name="Typo")
    start = monday(2)
    for bad in ("gujarat/ahmedabad/bopla", "gujarat/ahmedabad", "gujarat", "nowhere/at/all"):
        with pytest.raises(booking.BookingError, match="not a published locality page"), sp(adb):
            booking.book(adb, a, bad, 0, start, weeks=1, holder="alice")
    assert adb.execute("SELECT count(*) FROM ads.placement").fetchone() == (
        0,
    )  # nothing was held or booked
    assert booking.book(adb, a, PAGE, 0, start, weeks=1, holder="alice")  # the real page works
    # a stale page_state row (locality later renamed/removed) must not make the old path bookable
    adb.execute(
        "INSERT INTO page_state (path, content_hash) VALUES ('/gujarat/ahmedabad/oldname', 'h')"
    )
    with pytest.raises(booking.BookingError, match="not a published locality page"), sp(adb):
        booking.book(adb, a, "gujarat/ahmedabad/oldname", 0, start, weeks=1, holder="alice")
    publish_page(adb, "gujarat/ahmedabad/oldname")
    adb.execute(
        "UPDATE area SET name='New Name' WHERE level='locality' AND name='Oldname'"
    )  # renamed
    with pytest.raises(booking.BookingError, match="not a published locality page"), sp(adb):
        booking.book(adb, a, "gujarat/ahmedabad/oldname", 0, start, weeks=1, holder="alice")


def test_the_launch_gate_counts_only_placements_on_reachable_pages(adb):
    for i in range(5):
        a = approved_broker(adb, slot="strip", name=f"Typo {i}")
        adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,%s,'strip',"
            " daterange(current_date - 1, current_date + 7))",
            (a, f"gujarat/ahmedabad/bopla{i}"),  # syntactically valid, no such page
        )
    gate = {c["id"]: c for c in launch_gate.checks(adb)}["pilot_advertisers"]
    assert gate["value"] == 0 and not gate["ok"]
    adb.execute(
        "INSERT INTO page_state (path, content_hash) VALUES ('/gujarat/ahmedabad/bopla1', 'h')"
    )  # stale row only
    assert {c["id"]: c for c in launch_gate.checks(adb)}["pilot_advertisers"]["value"] == 0
    adb.execute(
        "UPDATE ads.placement SET page_path = %s WHERE page_path = 'gujarat/ahmedabad/bopla0'",
        (PAGE,),
    )
    assert {c["id"]: c for c in launch_gate.checks(adb)}["pilot_advertisers"]["value"] == 1


def test_launch_gate_reads_live_data(adb):
    names = {c["id"]: c for c in launch_gate.checks(adb)}
    assert set(names) == {"pilot_advertisers", "verified_lead", "measurement_active"}
    assert not any(c["ok"] for c in names.values()) and launch_gate.ready(adb) is False
    for i in range(5):
        a = approved_broker(adb, slot="strip", name=f"Pilot {i}")
        adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,%s,'strip', daterange(current_date - 1, current_date + 7))",
            (a, f"gujarat/ahmedabad/p{i}"),
        )
        publish_page(adb, f"gujarat/ahmedabad/p{i}")
    mid = {c["id"]: c for c in launch_gate.checks(adb)}
    assert mid["pilot_advertisers"]["ok"] and mid["pilot_advertisers"]["value"] == 5
    assert launch_gate.ready(adb) is False  # no lead, no measurement yet
    pid, ad_id = adb.execute("SELECT id, ad_id FROM ads.placement LIMIT 1").fetchone()
    for kind, extra in (("lead_submitted", None), ("impression", (1500, 0.9))):
        adb.execute(
            "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket, visible_ms, visible_ratio, placement_id)"
            " VALUES ('s-12345678','gujarat/ahmedabad/p0','strip',%s,%s, date_trunc('minute', now()), %s,%s,%s)",
            (ad_id, kind, extra[0] if extra else None, extra[1] if extra else None, pid),
        )
    assert launch_gate.ready(adb) is True


def test_four_pilot_advertisers_are_not_enough(adb):
    for i in range(4):
        a = approved_broker(adb, slot="strip", name=f"Pilot {i}")
        adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,%s,'strip', daterange(current_date - 1, current_date + 7))",
            (a, f"gujarat/ahmedabad/p{i}"),
        )
        publish_page(adb, f"gujarat/ahmedabad/p{i}")
    check = {c["id"]: c for c in launch_gate.checks(adb)}["pilot_advertisers"]
    assert check["value"] == 4 and check["need"] == 5 and check["ok"] is False
