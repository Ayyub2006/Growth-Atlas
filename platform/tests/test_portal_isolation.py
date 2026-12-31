# ruff: noqa: F811, F401
"""Tenant isolation: an advertiser sees and changes only their own data (Plan 3 Task 5)."""

import csv
import io

import psycopg
import pytest

from tests.portal_support import (
    make_ad,
    make_advertiser,
    make_client,
    make_lead,
    make_placement,
    new_session,
    portal_dsn,
    signed_in,
    su,
    wipe,
)


@pytest.fixture
def two(su, make_client):
    a = make_advertiser(su, "Alpha Brokers")
    b = make_advertiser(su, "Bravo Brokers")
    data = {}
    for key, adv in (("a", a), ("b", b)):
        approved = make_ad(su, adv, status="approved", headline=f"{adv['id']} live headline")
        draft = make_ad(su, adv, slot="band", headline=f"{adv['id']} draft headline")
        data[key] = {
            "adv": adv,
            "approved": approved,
            "draft": draft,
            "placement": make_placement(su, approved, page=f"gujarat/ahmedabad/{key}-area"),
            "lead": make_lead(su, adv, notes=f"secret-note-{key}", ad_id=approved),
        }
    client, token = signed_in(make_client, a)
    return client, token, data


def test_my_placements_lists_only_my_own(two):
    client, _, data = two
    page = client.get("/advertiser/").text
    assert f"{data['a']['adv']['id']} live headline" in page
    assert f"{data['b']['adv']['id']} live headline" not in page
    assert "Bravo" not in page


def test_creative_lists_and_direct_urls_of_another_advertiser_are_404(two, su):
    client, _token, data = two
    listing = client.get("/advertiser/creatives").text
    assert f"{data['a']['adv']['id']} draft headline" in listing
    assert f"{data['b']['adv']['id']} draft headline" not in listing
    for key in ("draft", "approved"):
        assert client.get(f"/advertiser/creatives/{data['b'][key]}").status_code == 404
    assert client.get(f"/advertiser/creatives/{data['a']['draft']}").status_code == 200


def test_editing_or_submitting_another_advertisers_ad_by_id_changes_nothing(two, su):
    client, token, data = two
    victim = data["b"]["draft"]
    edit = client.post(
        "/advertiser/creatives/save",
        data={"csrf_token": token, "ad_id": victim, "slot": "band", "headline": "hijacked",
              "body": "x", "cta_url": "https://evil.example/x", "rera_agent_no": "A/GJ/9"},
    )  # fmt: skip
    assert edit.status_code == 404
    assert (
        client.post(
            f"/advertiser/creatives/{victim}/submit", data={"csrf_token": token}
        ).status_code
        == 404
    )
    row = su.execute("SELECT headline, status FROM ads.ad WHERE id=%s", (victim,)).fetchone()
    assert row == (f"{data['b']['adv']['id']} draft headline", "draft")


def test_saving_a_new_ad_always_belongs_to_my_advertiser(two, su):
    client, token, data = two
    r = client.post(
        "/advertiser/creatives/save",
        data={"csrf_token": token, "slot": "card1", "headline": "Mine", "body": "b",
              "cta_url": "https://example.com/a", "rera_agent_no": "A/GJ/1",
              "advertiser_id": data["b"]["adv"]["id"]},
        follow_redirects=False,
    )  # fmt: skip
    assert r.status_code == 303
    owner = su.execute("SELECT advertiser_id FROM ads.ad WHERE headline='Mine'").fetchone()[0]
    assert owner == data["a"]["adv"]["id"]  # a forged advertiser_id field is ignored


def test_another_advertisers_lead_cannot_be_updated_and_leaves_no_audit(two, su):
    client, token, data = two
    victim = data["b"]["lead"]
    r = client.post(
        f"/advertiser/leads/{victim}",
        data={"csrf_token": token, "status": "won", "notes": "stolen", "follow_up": ""},
    )
    assert r.status_code == 404
    assert su.execute(
        "SELECT status, notes FROM portal.lead_crm WHERE id=%s", (victim,)
    ).fetchone() == ("new", "secret-note-b")
    assert su.execute("SELECT count(*) FROM portal.crm_audit").fetchone()[0] == 0


def test_csv_export_holds_only_my_leads(two):
    client, _token, _data = two
    r = client.get("/advertiser/leads.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert "secret-note-a" in r.text and "secret-note-b" not in r.text
    rows = list(csv.reader(io.StringIO(r.text)))
    assert len(rows) == 2 and rows[0][0] == "lead_id"  # header + my one lead


def test_funnel_page_shows_only_my_placements(two, su):
    client, _token, data = two
    page = client.get("/advertiser/funnel").text
    assert f"{data['a']['adv']['id']} live headline" in page
    assert f"{data['b']['adv']['id']} live headline" not in page


def test_database_functions_key_on_the_session_not_on_an_argument(two, su, portal_dsn):
    """Even with raw SQL access as the service role, another tenant's rows are unreachable: every
    function resolves the advertiser from the session hash, and there is no advertiser argument."""
    _, _, data = two
    hash_a = new_session(su, data["a"]["adv"])
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        mine = conn.execute(
            "SELECT portal.ad_get(%s, %s)", (hash_a, data["a"]["draft"])
        ).fetchone()[0]
        theirs = conn.execute(
            "SELECT portal.ad_get(%s, %s)", (hash_a, data["b"]["draft"])
        ).fetchone()[0]
        assert mine["headline"].endswith("draft headline") and theirs is None
        assert (
            conn.execute("SELECT count(*) FROM portal.lead_list(%s)", (hash_a,)).fetchone()[0] == 1
        )
        assert (
            conn.execute(
                "SELECT portal.lead_update(%s,%s,'won','x',NULL)", (hash_a, data["b"]["lead"])
            ).fetchone()[0]
            is False
        )
        none = conn.execute(
            "SELECT count(*) FROM portal.my_placements(%s)", ("not-a-session",)
        ).fetchone()[0]
        assert none == 0  # an unknown or expired session sees nothing


def test_status_changes_are_audited(two, su):
    client, token, data = two
    lead = data["a"]["lead"]
    r = client.post(
        f"/advertiser/leads/{lead}",
        data={
            "csrf_token": token,
            "status": "contacted",
            "notes": "called",
            "follow_up": "2027-02-01",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert su.execute(
        "SELECT status, notes, follow_up::text FROM portal.lead_crm WHERE id=%s", (lead,)
    ).fetchone() == ("contacted", "called", "2027-02-01")
    audit = su.execute(
        "SELECT from_status, to_status, user_id FROM portal.crm_audit WHERE lead_id=%s", (lead,)
    ).fetchall()
    assert audit == [("new", "contacted", data["a"]["adv"]["user_id"])]
    bad = client.post(
        f"/advertiser/leads/{lead}",
        data={"csrf_token": token, "status": "closed-ish", "notes": "", "follow_up": ""},
    )
    assert bad.status_code == 400


def test_csv_cells_that_look_like_formulas_are_neutralised(two, su):
    client, _token, data = two
    su.execute("UPDATE portal.lead_crm SET notes='=HYPERLINK(1)' WHERE id=%s", (data["a"]["lead"],))
    assert "'=HYPERLINK(1)" in client.get("/advertiser/leads.csv").text


def test_lead_crm_shell_explains_why_it_is_empty(su, make_client):
    adv = make_advertiser(su, "Quiet Brokers")
    client, _ = signed_in(make_client, adv)
    page = client.get("/advertiser/leads").text
    assert "No leads yet" in page and "verified" in page
