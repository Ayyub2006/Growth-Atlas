# ruff: noqa: F811, F401
"""Audit-log explorer (migration 0084): admin-only, one list over the three logs, filtered, paged, CSV safe, listing-site names masked."""

import pytest

from tests.test_ads_model import adb
from tests.test_console_admin_read import API, _mounted, admin_client
from tests.test_members import _env, client, reg


def seed(pg):
    pg.execute("INSERT INTO members.admin_write_log(actor_member_id, route, target, detail) VALUES ((SELECT min(id) FROM members.member), 'POST /admin/x', 'magicbricks:thing', '{\"n\": 1}')")
    pg.execute("INSERT INTO ads.audit_log(actor, action, scope, target_id, detail) VALUES ('member:1', 'cancel_booking', 'placement', 7, '{\"reason\": \"=HYPERLINK(1)\"}')")
    pg.execute("INSERT INTO members.audit(actor, action, target, detail) VALUES ((SELECT min(id) FROM members.member), 'advertiser_lead_update', 5, '{}')")


def test_audit_refuses_anonymous_and_stale_step_up(client, adb):
    assert client.get(API + "/admin/audit-log").status_code == 401
    admin_client(client, adb)
    seed(adb)
    assert client.get(API + "/admin/audit-log").status_code == 200
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + "/admin/audit-log").status_code == 403


def test_audit_filters_paging_masking_and_csv(client, adb):
    admin_client(client, adb)
    seed(adb)
    body = client.get(API + "/admin/audit-log").json()
    assert body["total"] >= 3 and "magicbricks" not in str(body).lower()
    assert client.get(API + "/admin/audit-log?log=ads").json()["total"] == 1
    assert client.get(API + "/admin/audit-log?q=cancel").json()["rows"][0]["action"] == "cancel_booking"
    assert len(client.get(API + "/admin/audit-log?size=1").json()["rows"]) == 1
    assert client.get(API + "/admin/audit-log?frm=2999-01-01").json()["total"] == 0
    for bad in ("log=nope", "q=%3Cscript%3E", "frm=notadate", "size=9999", "page=0", "fmt=xml"):
        assert client.get(API + "/admin/audit-log?" + bad).status_code == 400
    r = client.get(API + "/admin/audit-log?fmt=csv&log=ads")
    assert r.headers["content-type"].startswith("text/csv") and "no-store" in r.headers["cache-control"]
    assert "'=HYPERLINK" not in r.text and "cancel_booking" in r.text


def test_data_ops_admin_only_and_shape(client, adb):
    assert client.get(API + "/admin/data-ops").status_code == 401
    admin_client(client, adb)
    adb.execute(
        "INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, usable, native_id, drop_id, last_seen) "
        "VALUES ('magicbricks:sale:Q1', 'magicbricks', 'sale', 'Surat', true, 'Q1', 'd1', now())"
    )
    body = client.get(API + "/admin/data-ops").json()
    assert body["listing_total"] == 1 and body["cities"][0]["city"] == "Surat" and body["cities"][0]["days_old"] == 0
    assert "magicbricks" not in str(body).lower() and isinstance(body["drops"], list)
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + "/admin/data-ops").status_code == 403


def test_global_search_admin_only_no_email_masked(client, adb):
    assert client.get(API + "/admin/search?q=ab").status_code == 401
    admin_client(client, adb)
    adb.execute("INSERT INTO ads.advertiser(name, kind) VALUES ('Zephyr Builders', 'project')")
    adb.execute(
        "INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, locality, title, usable, native_id, drop_id) "
        "VALUES ('magicbricks:sale:S1', 'magicbricks', 'sale', 'Surat', 'Zephyr Park', '2 BHK in Zephyr Park', true, 'S1', 'd1')"
    )
    body = client.get(API + "/admin/search?q=zephyr").json()
    assert [a["name"] for a in body["advertisers"]] == ["Zephyr Builders"] and len(body["listings"]) == 1
    assert "magicbricks" not in str(body).lower() and "@" not in str(body)
    assert client.get(API + "/admin/search?q=z").json() == {"members": [], "advertisers": [], "listings": []}
    assert client.get(API + "/admin/search?q=%3Cb%3E").status_code == 400
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + "/admin/search?q=zephyr").status_code == 403


def test_attention_admin_only_and_counts(client, adb):
    assert client.get(API + "/admin/attention").status_code == 401
    admin_client(client, adb)
    body = client.get(API + "/admin/attention").json()
    assert body["creatives_waiting"] == 0 and body["stale_cities"] == [] and body["problem_deliveries"] == []
    adb.execute(
        "INSERT INTO ext_macpc.listing_detail (lkey, source_id, listing_type, city, usable, native_id, drop_id, last_seen) "
        "VALUES ('magicbricks:sale:O1', 'magicbricks', 'sale', 'Rajkot', true, 'O1', 'd1', now() - interval '20 days')"
    )
    assert client.get(API + "/admin/attention").json()["stale_cities"][0]["city"] == "Rajkot"
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + "/admin/attention").status_code == 403


def test_no_two_routes_share_a_method_and_path(client, adb):
    """A later router silently shadows an earlier route with the same path (the audit explorer once hid the Activity feed)."""
    admin_client(client, adb)
    seen: dict[tuple[str, str], int] = {}
    for r in client.app.routes:
        for m in getattr(r, "methods", None) or ():
            seen[(m, r.path)] = seen.get((m, r.path), 0) + 1
    assert [k for k, n in seen.items() if n > 1] == []
