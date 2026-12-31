# ruff: noqa: F811, F401
"""Console single sign-in steps 1 and 2: the advertiser member role (invited only, bound to ONE advertiser, read from the session in the
database) and the read-only admin pilot views (admin + fresh authenticator step-up, aggregates only)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from atlas_platform.ads import launch_gate, reporting
from tests.test_ads_model import ad, adb, advertiser, approve
from tests.test_members import BASE, EMAIL, KEY, _env, client, enrol, login, make_admin, reg

OTHER = "other@example.com"
ADV_MEMBER = "adv@example.com"
PAGE = "gujarat/ahmedabad/bopal"
DAY = date(2027, 1, 15)
LIVE = "'[2026-12-01,2027-03-01)'"


def bind(pg, email, adv_id):
    pg.execute("SELECT set_config('atlas.pii_key', %s, false)", (KEY,))
    return pg.execute("SELECT members.cli_bind_advertiser(%s, %s)", (email, adv_id)).fetchone()[0]


def seed_advertiser(adb, name, lane, n_ads=1):
    """An advertiser with approved ads on a placement, a lead row and one impression; returns (advertiser id, placement id)."""
    adv = advertiser(adb, name=name)
    pid = None
    for i in range(n_ads):
        a = ad(adb, adv)
        approve(adb, a)
        pid = adb.execute(
            f"INSERT INTO ads.placement (ad_id, page_path, slot, lane, during) VALUES (%s, %s, 'strip', %s, {LIVE}) RETURNING id",
            (a, PAGE, lane + i),
        ).fetchone()[0]
        adb.execute(
            "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket, visible_ms, visible_ratio, placement_id)"
            " VALUES ('s1', %s, 'strip', %s, 'impression', '2027-01-15 10:00+05:30', 2000, 0.9, %s)",
            (PAGE, a, pid),
        )
    return adv, pid


def signed_in_advertiser(client, adb, email, adv_id):
    reg(client, email=email)
    assert bind(adb, email, adv_id) is True
    assert login(client, email=email).status_code == 200


# ── step 1: the advertiser role


def test_advertiser_a_never_reads_advertiser_b(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0, n_ads=2)
    b, _ = seed_advertiser(adb, "Beta Realty", 3, n_ads=1)
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    other = TestClient(client.app, base_url=BASE)
    signed_in_advertiser(other, adb, OTHER, b)
    mine = client.get("/api/v1/auth/advertiser/summary").json()
    theirs = other.get("/api/v1/auth/advertiser/summary").json()
    assert mine["advertiser"] == "Alpha Builders" and mine["ads_by_status"] == {"approved": 2}
    assert theirs["advertiser"] == "Beta Realty" and theirs["ads_by_status"] == {"approved": 1}
    # a request cannot name another advertiser: the id is not an input, and a query string is ignored
    assert client.get("/api/v1/auth/advertiser/summary", params={"advertiser_id": b}).json()["advertiser"] == "Alpha Builders"
    # and the database helper itself answers only for the session's own member
    h_a = adb.execute("SELECT token_hash FROM members.session s JOIN members.member m ON m.id = s.member_id WHERE m.advertiser_id = %s", (a,)).fetchone()[0]
    assert adb.execute("SELECT members.my_advertiser(%s)", (h_a,)).fetchone()[0] == a


def test_advertiser_summary_needs_a_session_and_the_advertiser_role(client, adb):
    _a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    assert client.get("/api/v1/auth/advertiser/summary").status_code == 401
    reg(client)
    assert client.get("/api/v1/auth/advertiser/summary").status_code == 403  # a plain member
    make_admin(adb)
    login(client)
    assert client.get("/api/v1/auth/advertiser/summary").status_code == 403  # an admin is not an advertiser


def test_a_plain_member_cannot_become_an_advertiser_through_any_public_route(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    reg(client)
    make_admin(adb)
    login(client)
    enrol(client)
    two = TestClient(client.app, base_url=BASE)
    reg(two, email=OTHER)
    tid = next(u["id"] for u in client.get("/api/v1/auth/admin/users").json()["users"] if u["email"] == OTHER)
    # the admin route refuses it (409), in the API and again in the database
    r = client.post(f"/api/v1/auth/admin/users/{tid}/role", json={"role": "advertiser"})
    assert r.status_code == 409 and r.json()["error"] == "invited_only"
    assert adb.execute("SELECT members.admin_set_role(%s, %s, 'advertiser')", (
        adb.execute("SELECT token_hash FROM members.session s JOIN members.member m ON m.id = s.member_id WHERE m.role = 'admin'").fetchone()[0], tid)).fetchone()[0] is False
    # the member's own routes cannot do it either: the register body has no role, and a password change or login leaves the role alone
    assert reg(TestClient(client.app, base_url=BASE), email="x@example.com").json()["user"]["role"] == "member"
    # cli_set_role refuses it, and the invitation function is not callable by the API role
    adb.execute("SELECT set_config('atlas.pii_key', %s, false)", (KEY,))
    assert adb.execute("SELECT members.cli_set_role(%s, 'advertiser')", (OTHER,)).fetchone()[0] is False
    with pytest.raises(Exception, match="permission denied"), adb.transaction():
        adb.execute("SET LOCAL ROLE atlas_public")
        adb.execute("SELECT members.cli_bind_advertiser(%s, %s)", (OTHER, a))
    assert two.get("/api/v1/auth/me").json()["user"]["role"] == "member"


def test_the_invitation_binds_one_active_advertiser_and_any_other_role_change_clears_it(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    reg(client, email=ADV_MEMBER)
    assert bind(adb, ADV_MEMBER, 999999) is False  # no such advertiser
    assert bind(adb, ADV_MEMBER, a) is True
    assert bind(adb, ADV_MEMBER, a) is False  # only a plain member can be invited
    assert adb.execute("SELECT role, advertiser_id FROM members.member WHERE advertiser_id = %s", (a,)).fetchone() == ("advertiser", a)
    with pytest.raises(Exception, match="member_advertiser_bound"), adb.transaction():  # a binding on a non-advertiser row is impossible
        adb.execute("UPDATE members.member SET role = 'member' WHERE advertiser_id = %s", (a,))
    reg(client, email=EMAIL)
    make_admin(adb)
    login(client)
    enrol(client)
    mid = next(u["id"] for u in client.get("/api/v1/auth/admin/users").json()["users"] if u["email"] == ADV_MEMBER)
    assert client.post(f"/api/v1/auth/admin/users/{mid}/role", json={"role": "member"}).status_code == 200
    assert adb.execute("SELECT role, advertiser_id FROM members.member WHERE id = %s", (mid,)).fetchone() == ("member", None)


def test_a_suspended_advertiser_resolves_to_nobody(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    assert client.get("/api/v1/auth/advertiser/summary").status_code == 200
    adb.execute("UPDATE ads.advertiser SET status = 'suspended' WHERE id = %s", (a,))
    assert client.get("/api/v1/auth/advertiser/summary").status_code == 403


# ── step 2: admin pilot views


PILOT = ("gate", "bookings", "funnels")


def admin_client(client, adb):
    reg(client)
    make_admin(adb)
    login(client)
    enrol(client)
    return client


@pytest.mark.parametrize("name", PILOT)
def test_pilot_routes_401_without_a_session_and_403_for_non_admins_or_without_step_up(client, adb, name):
    url = f"/api/v1/auth/admin/pilot/{name}"
    assert client.get(url).status_code == 401
    reg(client)
    assert client.get(url).status_code == 403  # a plain member
    make_admin(adb)
    login(client)
    r = client.get(url)  # an admin without the step-up
    assert r.status_code == 403 and r.json()["error"] == "step_up_required"
    enrol(client)
    assert client.get(url).status_code == 200


def test_pilot_routes_refuse_an_advertiser_and_the_database_functions_recheck(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    for name in PILOT:
        assert client.get(f"/api/v1/auth/admin/pilot/{name}").status_code == 403
    h = adb.execute("SELECT token_hash FROM members.session").fetchone()[0]
    for fn in ("admin_pilot_gate(%s)", "admin_pilot_bookings(%s)"):
        with pytest.raises(Exception, match="not allowed"), adb.transaction():
            adb.execute("SET LOCAL ROLE atlas_public")
            adb.execute(f"SELECT members.{fn}", (h,))


def test_pilot_views_match_the_admin_portal_queries_and_carry_no_personal_data(client, adb):
    _a, pid_a = seed_advertiser(adb, "Alpha Builders", 0)
    seed_advertiser(adb, "Beta Realty", 3)
    adb.execute("INSERT INTO ads.booking_hold (page_path, slot, lane, week_start, holder, expires_at) VALUES (%s, 'strip', 4, '2027-01-04', 'alice-the-admin', now() + interval '1 hour')", (PAGE,))
    adb.execute("INSERT INTO ads.delivery_daily (day, page_path, slot, placement_id, reason, n) VALUES (%s, %s, 'strip', %s, 'served', 3)", (DAY, PAGE, pid_a))
    admin_client(client, adb)
    gate = client.get("/api/v1/auth/admin/pilot/gate").json()
    want = launch_gate.checks(adb)  # the admin portal's own function, run as the owner
    assert [(c["id"], c["value"], c["need"], c["ok"]) for c in gate["checks"]] == [(c["id"], c["value"], c["need"], c["ok"]) for c in want]
    assert gate["ready"] is False
    book = client.get("/api/v1/auth/admin/pilot/bookings")
    assert {p["advertiser"] for p in book.json()["placements"]} == {"Alpha Builders", "Beta Realty"}
    assert len(book.json()["holds"]) == 1 and "holder" not in book.text and "alice-the-admin" not in book.text
    fun = client.get("/api/v1/auth/admin/pilot/funnels", params={"from": DAY.isoformat(), "to": DAY.isoformat()}).json()
    ref = {r["placement_id"]: r for r in reporting.funnel(adb, DAY, DAY)}
    for row in fun["rows"]:
        r = ref[row["placement_id"]]
        assert (row["eligible"], row["served"], row["viewable"], row["opens"], row["form_starts"], row["verified_leads"]) == (
            r["eligible"], r["served"], r["viewable"], r["open"], r["form_start"], r["verified_lead"])
    assert {t["advertiser"]: t["viewable"] for t in fun["totals"]} == {"Alpha Builders": 1, "Beta Realty": 1}
    assert {t["advertiser"]: t["served"] for t in fun["totals"]}["Alpha Builders"] == 3
    for text in (str(gate), book.text, str(fun)):
        assert "@" not in text and "email" not in text and "phone" not in text


def test_pilot_funnel_range_is_validated(client, adb):
    admin_client(client, adb)
    url = "/api/v1/auth/admin/pilot/funnels"
    assert client.get(url, params={"from": "nope"}).status_code == 400
    assert client.get(url, params={"from": "2027-02-01", "to": "2027-01-01"}).status_code == 400
    assert client.get(url, params={"from": "2025-01-01", "to": "2027-01-01"}).status_code == 400
    assert client.get(url).status_code == 200


def test_pilot_read_routes_take_no_writes(client, adb):
    """The read views stay GET-only; the pilot WRITES (advertisers, creative review, bookings) live on their own audited routes (console_admin_write)."""
    admin_client(client, adb)
    for name in PILOT:
        if name == "bookings":  # POST /admin/pilot/bookings is the audited booking write
            continue
        assert client.post(f"/api/v1/auth/admin/pilot/{name}").status_code == 405
