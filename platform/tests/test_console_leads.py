# ruff: noqa: F811, F401, RUF059
"""Advertiser lead management (P1-5): search, filters, pagination, bulk status and filtered CSV over the signed-in advertiser's OWN leads.

Isolation has a positive control (the advertiser's own leads show, with the other advertiser's leads present), every write is refused for non-advertisers
and cross-origin requests, the database functions refuse a bad session on their own, and no contact field exists in any reply.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform.members import console_leads, console_portal
from tests.test_ads_model import adb
from tests.test_members import BASE, _env, client, reg
from tests.test_members_advertiser import ADV_MEMBER, OTHER, seed_advertiser, signed_in_advertiser

API = "/api/v1/auth/advertiser"


@pytest.fixture(autouse=True)
def _reset():
    console_portal._csv._q.clear()
    console_leads._csv._q.clear()


def lead(adb, adv, ad_id=None, status="new", notes="", at="2027-01-12 10:00+05:30"):
    return adb.execute(
        "INSERT INTO portal.lead_crm (advertiser_id, ad_id, status, notes, received_at) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (adv, ad_id, status, notes, at),
    ).fetchone()[0]


def ad_of(adb, pid):
    return adb.execute("SELECT ad_id FROM ads.placement WHERE id = %s", (pid,)).fetchone()[0]


@pytest.fixture
def world(client, adb):
    a, pa = seed_advertiser(adb, "Alpha Builders", 0, n_ads=2)
    b, pb = seed_advertiser(adb, "Beta Realty", 3)
    ads = [
        r[0]
        for r in adb.execute(
            "SELECT id FROM ads.ad WHERE advertiser_id = %s ORDER BY id", (a,)
        ).fetchall()
    ]
    mine = [
        lead(adb, a, ads[0], "new", "called twice", "2027-01-10 10:00+05:30"),
        lead(adb, a, ads[0], "contacted", "wants 3BHK", "2027-01-11 10:00+05:30"),
        lead(adb, a, ads[1], "won", "100%_sure", "2027-01-12 10:00+05:30"),
        lead(adb, a, ads[1], "lost", "", "2027-01-13 10:00+05:30"),
    ]
    theirs = [lead(adb, b, ad_of(adb, pb), "new", "called twice secret", "2027-01-12 10:00+05:30")]
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    return a, b, ads, mine, theirs


def ids(r):
    return [x["lead_id"] for x in r.json()["leads"]]


def test_search_filters_and_own_rows_only(client, adb, world):
    a, b, ads, mine, theirs = world
    allr = client.get(f"{API}/leads-search")
    assert (
        allr.status_code == 200 and allr.json()["total"] == 4 and ids(allr) == mine[::-1]
    )  # newest first, never Beta's lead
    assert ids(client.get(f"{API}/leads-search", params={"q": "called"})) == [
        mine[0]
    ]  # Beta's "called twice secret" is invisible
    assert ids(client.get(f"{API}/leads-search", params={"status": "won"})) == [mine[2]]
    assert sorted(ids(client.get(f"{API}/leads-search", params={"ad_id": ads[1]}))) == sorted(
        mine[2:]
    )
    assert ids(
        client.get(f"{API}/leads-search", params={"from": "2027-01-11", "to": "2027-01-12"})
    ) == [mine[2], mine[1]]
    assert (
        ids(client.get(f"{API}/leads-search", params={"q": "Bopal"})) == mine[::-1]
    )  # matches the creative headline / page, not only notes
    assert ids(client.get(f"{API}/leads-search", params={"q": "100%"})) == [
        mine[2]
    ]  # % is literal, not a wildcard
    assert ids(client.get(f"{API}/leads-search", params={"q": "%"})) == [mine[2]]
    assert client.get(f"{API}/leads-search", params={"q": "zzz"}).json()["total"] == 0
    other = TestClient(client.app, base_url=BASE)
    signed_in_advertiser(other, adb, OTHER, b)
    assert ids(other.get(f"{API}/leads-search")) == theirs  # positive control
    keys = {
        "lead_id",
        "received_at",
        "ad_id",
        "headline",
        "page_path",
        "status",
        "notes",
        "follow_up",
    }
    assert all(
        set(x) == keys for x in allr.json()["leads"]
    )  # exactly the existing fields: no contact field exists


def test_pagination(client, adb, world):
    a, *_ = world
    for i in range(30):
        lead(adb, a, None, "new", f"bulk {i}", f"2027-02-{i % 28 + 1:02d} 10:00+05:30")
    p1 = client.get(f"{API}/leads-search").json()
    p2 = client.get(f"{API}/leads-search", params={"page": 2}).json()
    assert (
        p1["total"] == 34 and p1["pages"] == 2 and len(p1["leads"]) == 25 and len(p2["leads"]) == 9
    )
    assert not {x["lead_id"] for x in p1["leads"]} & {x["lead_id"] for x in p2["leads"]}
    assert client.get(f"{API}/leads-search", params={"page": 0}).status_code == 400
    assert client.get(f"{API}/leads-search", params={"page": "x"}).status_code == 400


def test_bad_filters_are_refused(client, adb, world):
    for params in (
        {"status": "bogus"},
        {"ad_id": "abc"},
        {"from": "nope"},
        {"from": "2027-02-01", "to": "2027-01-01"},
    ):
        assert client.get(f"{API}/leads-search", params=params).status_code == 400


def test_bulk_status_changes_only_own_leads_and_audits_each(client, adb, world):
    a, b, ads, mine, theirs = world
    r = client.post(
        f"{API}/leads-bulk-status",
        json={"ids": [mine[0], mine[1], theirs[0], 99999999], "status": "site_visit"},
    )
    assert r.status_code == 200 and r.json()["changed"] == 2
    st = dict(adb.execute("SELECT id, status FROM portal.lead_crm").fetchall())
    assert (
        st[mine[0]] == st[mine[1]] == "site_visit"
        and st[theirs[0]] == "new"
        and st[mine[2]] == "won"
    )
    audit = adb.execute(
        "SELECT target, detail->>'to', detail->>'bulk' FROM members.audit WHERE action = 'advertiser_lead_update' ORDER BY target"
    ).fetchall()
    assert audit == [(mine[0], "site_visit", "true"), (mine[1], "site_visit", "true")]
    again = client.post(f"{API}/leads-bulk-status", json={"ids": [mine[0]], "status": "site_visit"})
    assert again.json()["changed"] == 0  # nothing changed, nothing audited
    assert (
        client.post(
            f"{API}/leads-bulk-status", json={"ids": [mine[0]], "status": "bogus"}
        ).status_code
        == 422
    )
    assert (
        client.post(f"{API}/leads-bulk-status", json={"ids": [], "status": "won"}).status_code
        == 422
    )
    assert (
        client.post(
            f"{API}/leads-bulk-status", json={"ids": list(range(1, 102)), "status": "won"}
        ).status_code
        == 422
    )


def test_routes_refuse_anonymous_members_and_cross_origin(client, adb, world):
    a, b, ads, mine, theirs = world
    anon = TestClient(client.app, base_url=BASE)
    plain = TestClient(client.app, base_url=BASE)
    reg(plain, email="plain@example.com")
    for c, code in ((anon, 401), (plain, 403)):
        assert c.get(f"{API}/leads-search").status_code == code
        assert c.get(f"{API}/leads-export.csv").status_code == code
        assert (
            c.post(f"{API}/leads-bulk-status", json={"ids": [mine[0]], "status": "won"}).status_code
            == code
        )
    evil = client.post(
        f"{API}/leads-bulk-status",
        json={"ids": [mine[0]], "status": "won"},
        headers={"Origin": "https://evil.example"},
    )
    assert evil.status_code == 403 and evil.json()["error"] == "bad_origin"
    assert (
        adb.execute("SELECT status FROM portal.lead_crm WHERE id = %s", (mine[0],)).fetchone()[0]
        == "new"
    )
    assert (
        client.get(f"{API}/leads-export.csv", headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )


def test_filtered_csv_export_and_formula_guard(client, adb, world):
    a, b, ads, mine, theirs = world
    adb.execute(
        "UPDATE portal.lead_crm SET notes = %s WHERE id = %s", ('=HYPERLINK("http://x")', mine[1])
    )
    r = client.get(f"{API}/leads-export.csv", params={"status": "contacted"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.splitlines()
    assert (
        lines[0] == "lead_id,received_at,creative,page,status,notes,follow_up" and len(lines) == 2
    )
    assert lines[1].startswith(f"{mine[1]},2027-01-11T10:00+05:30,") and "'=HYPERLINK" in lines[1]
    every = client.get(f"{API}/leads-export.csv").text.splitlines()
    assert len(every) == 5 and str(theirs[0]) not in [x.split(",")[0] for x in every]


def test_database_functions_refuse_a_bad_session(client, adb, world):
    a, b, ads, mine, theirs = world
    h = adb.execute(
        "SELECT token_hash FROM members.session s JOIN members.member m ON m.id = s.member_id WHERE m.advertiser_id = %s",
        (a,),
    ).fetchone()[0]
    ok = adb.execute(
        "SELECT members.advertiser_leads_search(%s, NULL, NULL, NULL, NULL, NULL, 10, 0)->>'total'",
        (h,),
    ).fetchone()[0]
    assert ok == "4"
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute(
            "SELECT members.advertiser_leads_search(%s, NULL, NULL, NULL, NULL, NULL, 10, 0)",
            (b"\x00" * 32,),
        )
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
        adb.transaction(),
    ):
        adb.execute(
            "SELECT members.advertiser_leads_bulk_status(%s, ARRAY[1], 'won')", (b"\x00" * 32,)
        )
    with pytest.raises(psycopg.errors.InvalidParameterValue, match="bad paging"), adb.transaction():
        adb.execute(
            "SELECT members.advertiser_leads_search(%s, NULL, NULL, NULL, NULL, NULL, 0, 0)", (h,)
        )
