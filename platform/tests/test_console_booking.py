# ruff: noqa: F811, F401
"""Console admin: cancel / release a booking and refuse past-dated bookings (P1-3).

The database function is proven on its own (a bad or stale session is refused inside members.admin_cancel_booking, so removing that check fails
the test) and through the route (401 / 403 / cross-origin / stale step-up). A refused cancel leaves the booking and no admin_write_log row.
"""

from datetime import timedelta

import psycopg
import pytest

from atlas_platform.ads import booking, serving
from tests.portal_support import monday
from tests.test_ads_model import adb
from tests.test_members import BASE, _env, client, enrol, login, make_admin, reg
from tests.test_pilot_admin import PAGE, approved_broker, publish_page

API = "/api/v1/auth"


@pytest.fixture(autouse=True)
def _published(adb):
    publish_page(adb, PAGE)  # bookings are for published locality pages only


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def write_log(pg):
    return pg.execute(
        "SELECT route, target, detail FROM members.admin_write_log ORDER BY id"
    ).fetchall()


def running_placement(adb, ad_id, back=7, ahead=7):
    today = serving.today_ist()
    return adb.execute(
        "INSERT INTO ads.placement (ad_id, page_path, slot, lane, during)"
        " VALUES (%s, %s, 'feature', 0, daterange(%s, %s)) RETURNING id",
        (ad_id, PAGE, today - timedelta(days=back), today + timedelta(days=ahead)),
    ).fetchone()[0]


def count(adb, pid):
    return adb.execute("SELECT count(*) FROM ads.placement WHERE id = %s", (pid,)).fetchone()[0]


def test_booking_in_the_past_is_refused(adb):
    a = approved_broker(adb)
    with pytest.raises(booking.BookingError, match="in the past"):
        booking.book(adb, a, PAGE, 0, monday(-1), weeks=1, holder="alice")
    assert adb.execute("SELECT count(*) FROM ads.placement").fetchone()[0] == 0
    assert booking.book(adb, a, PAGE, 0, monday(2), weeks=1, holder="alice") > 0  # positive control


def test_cancel_removes_a_future_booking_and_frees_the_week(client, adb):
    a = approved_broker(adb)
    pid = booking.book(adb, a, PAGE, 0, monday(2), weeks=2, holder="alice")
    admin_client(client, adb)
    r = client.post(
        f"{API}/admin/pilot/bookings/{pid}/cancel", json={"reason": "advertiser withdrew"}
    )
    assert r.status_code == 200 and r.json()["outcome"] == "removed"
    assert count(adb, pid) == 0
    assert (
        booking.book(adb, a, PAGE, 0, monday(2), weeks=2, holder="bob") > 0
    )  # the weeks are free again
    (log,) = write_log(adb)
    assert log[0] == "POST /admin/pilot/bookings/cancel" and log[1] == f"placement:{pid}"
    assert log[2] == {"outcome": "removed"} and "withdrew" not in str(
        log
    )  # the reason is not in the admin log
    kept = adb.execute(
        "SELECT detail->>'reason' FROM ads.audit_log WHERE action = 'cancel_booking'"
    ).fetchone()[0]
    assert kept == "advertiser withdrew"


def test_cancel_ends_a_running_booking_today(client, adb):
    a = approved_broker(adb)
    pid = running_placement(adb, a)
    admin_client(client, adb)
    r = client.post(f"{API}/admin/pilot/bookings/{pid}/cancel", json={"reason": "paid late"})
    assert r.status_code == 200 and r.json()["outcome"] == "ended"
    upper = adb.execute("SELECT upper(during) FROM ads.placement WHERE id = %s", (pid,)).fetchone()[
        0
    ]
    assert upper == serving.today_ist()


def test_cancel_refuses_an_ended_unknown_or_unexplained_booking(client, adb):
    a = approved_broker(adb)
    ended = running_placement(adb, a, back=14, ahead=-7)
    admin_client(client, adb)
    r = client.post(f"{API}/admin/pilot/bookings/{ended}/cancel", json={"reason": "x"})
    assert r.status_code == 409 and "already ended" in r.json()["message"]
    assert (
        client.post(f"{API}/admin/pilot/bookings/99999/cancel", json={"reason": "x"}).status_code
        == 404
    )
    assert (
        client.post(f"{API}/admin/pilot/bookings/{ended}/cancel", json={"reason": "  "}).status_code
        == 400
    )
    assert client.post(f"{API}/admin/pilot/bookings/{ended}/cancel", json={}).status_code == 422
    assert write_log(adb) == []


def test_cancel_route_refuses_anonymous_member_cross_origin_and_stale_stepup(client, adb):
    a = approved_broker(adb)
    pid = booking.book(adb, a, PAGE, 0, monday(2), weeks=1, holder="alice")
    url, body = f"{API}/admin/pilot/bookings/{pid}/cancel", {"reason": "r"}
    assert client.post(url, json=body).status_code == 401
    reg(client)
    assert client.post(url, json=body).status_code == 403
    make_admin(adb)
    login(client)
    enrol(client)
    evil = client.post(url, json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"] == "bad_origin"
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    stale = client.post(url, json=body)
    assert stale.status_code == 403 and stale.json()["error"] == "step_up_required"
    assert count(adb, pid) == 1 and write_log(adb) == []


def test_database_refuses_cancel_without_a_fresh_admin_session(client, adb):
    a = approved_broker(adb)
    pid = booking.book(adb, a, PAGE, 0, monday(2), weeks=1, holder="alice")
    admin_client(client, adb)
    h = adb.execute("SELECT token_hash FROM members.session").fetchone()[0]
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute("SELECT members.admin_cancel_booking(%s, %s, 'r')", (b"\x00" * 32, pid))
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute("SELECT members.admin_cancel_booking(%s, %s, 'r')", (h, pid))
    assert count(adb, pid) == 1
