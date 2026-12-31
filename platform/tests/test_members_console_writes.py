# ruff: noqa: F811, F401
"""Console single sign-in steps 3 and 4: advertiser leads (own rows only), the audited admin write, CSRF/origin, step-up and append-only audit."""

import pytest
from fastapi.testclient import TestClient

from tests.test_ads_model import adb
from tests.test_members import BASE, EMAIL, _env, client, enrol, login, make_admin, reg
from tests.test_members_advertiser import ADV_MEMBER, OTHER, seed_advertiser, signed_in_advertiser

API = "/api/v1/auth"


def add_lead(pg, adv, note=""):
    return pg.execute("INSERT INTO portal.lead_crm (advertiser_id, notes) VALUES (%s, %s) RETURNING id", (adv, note)).fetchone()[0]


def source_id(pg):
    return pg.execute("SELECT id FROM source_registry ORDER BY id LIMIT 1").fetchone()[0]


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def test_advertiser_sees_and_updates_only_their_own_leads(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    b, _ = seed_advertiser(adb, "Beta Realty", 3)
    mine, theirs = add_lead(adb, a), add_lead(adb, b, "secret note")
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    leads = client.get(f"{API}/advertiser/leads", params={"advertiser_id": b}).json()["leads"]
    assert [row["lead_id"] for row in leads] == [mine]  # the query string cannot name another advertiser
    assert client.post(f"{API}/advertiser/leads/{theirs}", json={"status": "won"}).status_code == 404
    assert adb.execute("SELECT status, notes FROM portal.lead_crm WHERE id = %s", (theirs,)).fetchone() == ("new", "secret note")
    r = client.post(f"{API}/advertiser/leads/{mine}", json={"status": "contacted", "notes": "called", "follow_up": "2027-02-01"})
    assert r.status_code == 200
    assert adb.execute("SELECT status, notes FROM portal.lead_crm WHERE id = %s", (mine,)).fetchone() == ("contacted", "called")
    assert client.post(f"{API}/advertiser/leads/{mine}", json={"status": "bogus"}).status_code == 422
    assert [c["headline"] for c in client.get(f"{API}/advertiser/creatives").json()["creatives"]]  # own creatives only


def test_advertiser_routes_refuse_non_advertisers_and_cross_origin(client, adb):
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    lead = add_lead(adb, a)
    assert client.get(f"{API}/advertiser/leads").status_code == 401
    reg(client)
    assert client.get(f"{API}/advertiser/leads").status_code == 403
    assert client.post(f"{API}/advertiser/leads/{lead}", json={"status": "won"}).status_code == 403
    other = TestClient(client.app, base_url=BASE)
    signed_in_advertiser(other, adb, ADV_MEMBER, a)
    r = other.post(f"{API}/advertiser/leads/{lead}", json={"status": "won"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"] == "bad_origin"
    assert adb.execute("SELECT status FROM portal.lead_crm WHERE id = %s", (lead,)).fetchone()[0] == "new"


def test_admin_mapping_write_is_audited_and_append_only(client, adb):
    sid = source_id(adb)
    admin_client(client, adb)
    ok = {"mapping": {"source_key": "Project ID", "name": "Name"}}
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json=ok).status_code == 200
    assert client.get(f"{API}/admin/sources/{sid}/mapping").json()["mapping"] == ok["mapping"]
    writes = client.get(f"{API}/admin/writes").json()["writes"]
    assert len(writes) == 1 and writes[0]["target"] == sid and writes[0]["detail"]["fields"] == 2
    assert "Project ID" not in str(writes)  # counts only, no column names or values
    with pytest.raises(Exception, match="append-only"), adb.transaction():
        adb.execute("UPDATE members.admin_write_log SET route = 'x'")
    with pytest.raises(Exception, match="append-only"), adb.transaction():
        adb.execute("DELETE FROM members.admin_write_log")
    with pytest.raises(Exception, match="append-only"), adb.transaction():
        adb.execute("TRUNCATE members.admin_write_log")


def test_mapping_takes_the_source_label_the_page_shows(client, adb):
    adb.execute(
        "INSERT INTO source_registry (id, origin_family, measure_type, allowed_area_levels) "
        "SELECT 'drive_squareyards', origin_family, measure_type, allowed_area_levels FROM source_registry LIMIT 1"
    )
    admin_client(client, adb)
    shown = "drive_Source B"  # what the sources page lists for that id
    ok = {"mapping": {"source_key": "Project ID", "name": "Name"}}
    assert client.post(f"{API}/admin/sources/{shown}/mapping", json=ok).status_code == 200
    assert client.get(f"{API}/admin/sources/{shown}/mapping").json()["mapping"] == ok["mapping"]
    assert client.get(f"{API}/admin/sources/drive_squareyards/mapping").status_code == 200
    shown_back = client.get(f"{API}/admin/sources/{shown}/mapping").text
    assert "squareyards" not in shown_back.lower() and shown in shown_back  # the reply never names the listing site
    assert "squareyards" not in client.get(f"{API}/admin/writes").text.lower()


def test_admin_mapping_write_rules(client, adb):
    sid = source_id(adb)
    admin_client(client, adb)
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"name": "Name"}}).status_code == 400  # no source_key
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"source_key": "id", "name": "Mobile Number"}}).status_code == 400  # contact column
    assert client.post(f"{API}/admin/sources/no-such-source/mapping", json={"mapping": {"source_key": "id"}}).status_code == 404
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"source_key": "id"}}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert adb.execute("SELECT count(*) FROM members.admin_write_log").fetchone()[0] == 0  # refused writes leave no row and no change


def test_admin_write_needs_a_fresh_step_up_in_the_api_and_the_database(client, adb):
    sid = source_id(adb)
    admin_client(client, adb)
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    r = client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"source_key": "id"}})
    assert r.status_code == 403 and r.json()["error"] == "step_up_required"
    h = adb.execute("SELECT token_hash FROM members.session").fetchone()[0]
    with pytest.raises(Exception, match="not allowed"), adb.transaction():  # the database refuses even if the API check were removed
        adb.execute("SELECT members.admin_set_source_mapping(%s, %s, '{\"source_key\": \"id\"}')", (h, sid))
    assert adb.execute("SELECT count(*) FROM members.admin_write_log").fetchone()[0] == 0


def test_a_member_and_an_advertiser_cannot_write_as_admin(client, adb):
    sid = source_id(adb)
    a, _ = seed_advertiser(adb, "Alpha Builders", 0)
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"source_key": "id"}}).status_code == 401
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    assert client.post(f"{API}/admin/sources/{sid}/mapping", json={"mapping": {"source_key": "id"}}).status_code == 403
    assert client.get(f"{API}/admin/writes").status_code == 403
