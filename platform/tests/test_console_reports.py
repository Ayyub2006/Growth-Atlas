# ruff: noqa: F811, F401
"""Advertiser analytics (P1-4): totals with previous-period change, the daily series, per-creative / per-page breakdowns and CSV, for the signed-in
advertiser only. Isolation has a positive control (A's own numbers show), the database functions refuse a bad session on their own, and spend is
reported honestly as 'not billed yet'."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform.members import console_portal, console_reports
from tests.test_ads_model import adb
from tests.test_members import BASE, _env, client, login, reg
from tests.test_members_advertiser import (
    ADV_MEMBER,
    OTHER,
    PAGE,
    seed_advertiser,
    signed_in_advertiser,
)

API = "/api/v1/auth/advertiser"
RANGE = {
    "from": "2027-01-10",
    "to": "2027-01-20",
}  # 11 days; the previous period is 2026-12-30 .. 2027-01-09


@pytest.fixture(autouse=True)
def _reset():
    console_portal._csv._q.clear()
    console_reports._csv._q.clear()


def event(adb, ad_id, pid, kind, when, page=PAGE):
    adb.execute(
        "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket, visible_ms, visible_ratio, placement_id)"
        " VALUES (%s, %s, 'strip', %s, %s, %s, 2000, 0.9, %s)",
        (f"s-{when}-{kind}", page, ad_id, kind, when, pid),
    )


def served(adb, pid, day, n, page=PAGE):
    adb.execute(
        "INSERT INTO ads.delivery_daily (day, page_path, slot, placement_id, reason, n) VALUES (%s, %s, 'strip', %s, 'served', %s)",
        (day, page, pid, n),
    )


def ad_of(adb, pid):
    return adb.execute("SELECT ad_id FROM ads.placement WHERE id = %s", (pid,)).fetchone()[0]


@pytest.fixture
def two(client, adb):
    """Alpha (signed in as `client`) and Beta, each with events in the range; Alpha also has events in the previous period."""
    a, pa = seed_advertiser(adb, "Alpha Builders", 0)
    b, pb = seed_advertiser(adb, "Beta Realty", 3)
    aa, ab = ad_of(adb, pa), ad_of(adb, pb)
    adb.execute("DELETE FROM ads.ad_event")  # the seed's impression is outside the ranges used here
    for i in range(4):
        event(adb, aa, pa, "impression", f"2027-01-12 10:0{i}+05:30")
    event(adb, aa, pa, "open", "2027-01-12 11:00+05:30")
    event(adb, aa, pa, "lead_submitted", "2027-01-13 09:00+05:30")
    event(adb, aa, pa, "impression", "2027-01-05 10:00+05:30")  # previous period: 1 viewable
    for i in range(7):
        event(
            adb, ab, pb, "impression", f"2027-01-12 12:0{i}+05:30"
        )  # Beta's numbers must never appear for Alpha
    served(adb, pa, "2027-01-12", 10)
    served(adb, pa, "2027-01-05", 2)
    served(adb, pb, "2027-01-12", 99)
    signed_in_advertiser(client, adb, ADV_MEMBER, a)
    return a, b, pa, pb, aa, ab


def test_totals_series_breakdown_and_previous_period_change(client, adb, two):
    r = client.get(f"{API}/analytics", params=RANGE)
    assert r.status_code == 200
    d = r.json()
    assert d["totals"] == {
        "served": 10,
        "viewable": 4,
        "clicks": 1,
        "form_starts": 0,
        "leads": 1,
        "ctr": 0.25,
    }
    assert d["previous"] == {"from": "2026-12-30", "to": "2027-01-09"}
    assert d["change"]["viewable"] == {"previous": 1, "change": 3, "change_pct": 300.0}
    assert (
        d["change"]["clicks"]["previous"] == 0 and d["change"]["clicks"]["change_pct"] is None
    )  # nothing to compare with: no made-up percent
    assert len(d["daily"]) == 11 and [x["day"] for x in d["daily"]][:2] == [
        "2027-01-10",
        "2027-01-11",
    ]
    by_day = {x["day"]: x for x in d["daily"]}
    assert (
        by_day["2027-01-12"]["viewable"] == 4
        and by_day["2027-01-12"]["clicks"] == 1
        and by_day["2027-01-12"]["served"] == 10
    )
    assert (
        by_day["2027-01-11"]["viewable"] == 0 and by_day["2027-01-11"]["ctr"] is None
    )  # zero-filled day, CTR undefined
    assert [c["headline"] for c in d["creatives"]] == ["2 BHK in Bopal"] and d["creatives"][0][
        "viewable"
    ] == 4
    assert [p["page_path"] for p in d["pages"]] == [PAGE] and d["pages"][0]["leads"] == 1
    assert d["billing"]["status"] == "not_billed" and "no spend" in d["billing"]["message"]
    assert "Beta" not in r.text and "99" not in str(d["totals"])


def test_another_advertiser_cannot_be_named(client, adb, two):
    _a, b, *_ = two
    r = client.get(f"{API}/analytics", params=RANGE | {"advertiser_id": b})
    assert r.json()["totals"]["viewable"] == 4  # Alpha's, not Beta's 7
    other = TestClient(client.app, base_url=BASE)
    signed_in_advertiser(other, adb, OTHER, b)
    assert (
        other.get(f"{API}/analytics", params=RANGE).json()["totals"]["viewable"] == 7
    )  # positive control


def test_analytics_refuses_anonymous_members_and_bad_ranges(client, adb, two):
    anon = TestClient(client.app, base_url=BASE)
    assert anon.get(f"{API}/analytics").status_code == 401
    plain = TestClient(client.app, base_url=BASE)
    reg(plain, email="plain@example.com")
    assert plain.get(f"{API}/analytics").status_code == 403
    assert plain.get(f"{API}/analytics.csv").status_code == 403
    assert (
        client.get(
            f"{API}/analytics", params={"from": "2027-02-01", "to": "2027-01-01"}
        ).status_code
        == 400
    )
    assert (
        client.get(
            f"{API}/analytics", params={"from": "2020-01-01", "to": "2027-01-01"}
        ).status_code
        == 400
    )
    assert client.get(f"{API}/analytics", params={"from": "nope"}).status_code == 400


def test_csv_views_and_formula_guard(client, adb, two):
    *_, aa, _ab = two
    adb.execute("UPDATE ads.ad SET headline = %s WHERE id = %s", ('=HYPERLINK("http://x")', aa))
    daily = client.get(f"{API}/analytics.csv", params=RANGE)
    assert daily.status_code == 200 and daily.headers["content-type"].startswith("text/csv")
    lines = daily.text.splitlines()
    assert lines[0] == "day,served,viewable,clicks,ctr,form_starts,leads" and len(lines) == 12
    assert "2027-01-12,10,4,1,0.25,0,0" in lines and "2027-01-13,0,0,0,,0,1" in lines
    cre = client.get(f"{API}/analytics.csv", params=RANGE | {"view": "creatives"}).text
    assert "'=HYPERLINK" in cre and ",=HYPERLINK" not in cre
    assert PAGE in client.get(f"{API}/analytics.csv", params=RANGE | {"view": "pages"}).text
    assert client.get(f"{API}/analytics.csv", params=RANGE | {"view": "x"}).status_code == 400
    bad = client.get(f"{API}/analytics.csv", params=RANGE, headers={"Sec-Fetch-Site": "cross-site"})
    assert bad.status_code == 403


def test_database_functions_refuse_a_bad_session(client, adb, two):
    a, *_ = two
    h = adb.execute(
        "SELECT token_hash FROM members.session s JOIN members.member m ON m.id = s.member_id WHERE m.advertiser_id = %s",
        (a,),
    ).fetchone()[0]
    for fn in ("advertiser_daily", "advertiser_breakdown"):
        assert adb.execute(
            f"SELECT members.{fn}(%s, '2027-01-10', '2027-01-12') IS NOT NULL", (h,)
        ).fetchone()[0]
        with (
            pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"),
            adb.transaction(),
        ):
            adb.execute(f"SELECT members.{fn}(%s, '2027-01-10', '2027-01-12')", (b"\x00" * 32,))
        with (
            pytest.raises(psycopg.errors.InvalidParameterValue, match="bad range"),
            adb.transaction(),
        ):
            adb.execute(f"SELECT members.{fn}(%s, '2027-01-12', '2027-01-10')", (h,))


def test_pure_helpers_never_invent_a_number():
    assert console_reports.ctr(1, 0) is None and console_reports.ctr(1, 4) == 0.25
    cur = {"served": 5, "viewable": 0, "clicks": 0, "form_starts": 0, "leads": 0, "ctr": None}
    prev = dict(cur) | {"viewable": 10, "ctr": 0.1}
    ch = console_reports.change(cur, prev)
    assert ch["viewable"] == {"previous": 10, "change": -10, "change_pct": -100.0}
    assert ch["ctr"] == {"previous": 0.1, "change": None, "change_pct": None}
