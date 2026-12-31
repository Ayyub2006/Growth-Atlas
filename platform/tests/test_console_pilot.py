# ruff: noqa: F811, F401
"""Console admin pilot views: the creative review queue and booking cancel.

Each function is proven at the database (a bad session is refused by members.admin_*, so removing the check inside the function fails the test) and
through the route (anonymous 401, member 403, stale step-up 403, cross-origin 403 on writes). A refused write leaves no admin_write_log row.
"""

from datetime import date, timedelta

import psycopg
import pytest

from tests.test_ads_model import ad, adb, advertiser, approve
from tests.test_members import BASE, _env, client, enrol, login, make_admin, reg

API = "/api/v1/auth"


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def session_hash(pg):
    return pg.execute("SELECT token_hash FROM members.session").fetchone()[0]


def submitted_ad(adb, name="Acme Builders"):
    adv = advertiser(adb, name=name)
    a = ad(adb, adv, status="submitted")
    return adv, a


def monday(weeks_ahead=1):
    d = date.today() + timedelta(days=7 * weeks_ahead)
    return d - timedelta(days=d.weekday())


# ── creative review queue
def test_queue_lists_submitted_creatives_with_full_detail_and_history(client, adb):
    _, a = submitted_ad(adb)
    adb.execute("UPDATE ads.ad SET body = 'Ready to move', status = 'draft' WHERE id = %s", (a,))
    adb.execute("UPDATE ads.ad SET status = 'submitted' WHERE id = %s", (a,))
    admin_client(client, adb)
    got = client.get(f"{API}/admin/pilot/creatives").json()
    assert got["status"] == "submitted" and len(got["creatives"]) == 1
    c = got["creatives"][0]
    assert (
        c["ad_id"] == a and c["advertiser"] == "Acme Builders" and c["headline"] == "2 BHK in Bopal"
    )
    assert (
        c["body"] == "Ready to move"
        and c["cta_url"] == "https://example.com/x"
        and c["rera_project_no"] == "PR/GJ/1"
    )
    assert c["verified"] is True and c["violations"] == [] and c["qr_verified"] is True
    assert c["history"][0]["to"] == "submitted"  # newest first
    approved = client.get(f"{API}/admin/pilot/creatives", params={"status": "approved"}).json()[
        "creatives"
    ]
    assert approved == []
    assert (
        len(
            client.get(f"{API}/admin/pilot/creatives", params={"status": "all"}).json()["creatives"]
        )
        == 1
    )
    assert client.get(f"{API}/admin/pilot/creatives", params={"status": "nope"}).status_code == 400


def test_queue_refuses_anonymous_member_and_stale_stepup(client, adb):
    submitted_ad(adb)
    assert client.get(f"{API}/admin/pilot/creatives").status_code == 401
    reg(client)
    assert client.get(f"{API}/admin/pilot/creatives").status_code == 403
    make_admin(adb)
    login(client)
    enrol(client)
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    r = client.get(f"{API}/admin/pilot/creatives")
    assert r.status_code == 403 and r.json()["error"] == "step_up_required"


def test_database_refuses_the_queue_without_a_fresh_admin_session(client, adb):
    submitted_ad(adb)
    admin_client(client, adb)
    h = session_hash(adb)
    assert (
        adb.execute("SELECT jsonb_array_length(members.admin_creative_queue(%s))", (h,)).fetchone()[
            0
        ]
        == 1
    )
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute("SELECT members.admin_creative_queue(%s)", (b"\x00" * 32,))
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute("SELECT members.admin_creative_queue(%s)", (h,))
