# ruff: noqa: F811, F401
"""Advertiser funnel: the A6 counts per placement and creative, and the 4-week estimate rule."""

from datetime import timedelta

import psycopg
import pytest

from atlas_platform.ads import reporting, serving
from tests.portal_support import (
    make_ad,
    make_advertiser,
    make_client,
    make_placement,
    new_session,
    portal_dsn,
    signed_in,
    su,
    wipe,
)

PAGE = "gujarat/ahmedabad/bopal"


def event(su, *, ad_id, placement_id, kind, session, minutes_ago=5, slot="strip", page=PAGE):
    su.execute(
        "INSERT INTO ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket,"
        " visible_ms, visible_ratio, placement_id)"
        " VALUES (%s,%s,%s,%s,%s, date_trunc('minute', now()) - make_interval(mins => %s),"
        " CASE WHEN %s = 'impression' THEN 1500 END, CASE WHEN %s = 'impression' THEN 0.9 END, %s)",
        (session, page, slot, ad_id, kind, minutes_ago, kind, kind, placement_id),
    )


def seed(su):
    adv = make_advertiser(su, "Funnel Brokers")
    ad_id = make_ad(su, adv, status="approved")
    pid = make_placement(su, ad_id)
    today = serving.today_ist()
    for reason, n in (
        ("served", 9),
        ("lost_rotation", 2),
        ("capped", 1),
        ("measurable", 5),
        ("reserved", 9),
    ):
        su.execute(
            "INSERT INTO ads.delivery_daily (day, page_path, slot, placement_id, reason, n)"
            " VALUES (%s,%s,'strip',%s,%s,%s)",
            (today, PAGE, pid, reason, n),
        )
    for i in range(4):
        event(su, ad_id=ad_id, placement_id=pid, kind="impression", session=f"sess-{i}-abcdef")
    event(su, ad_id=ad_id, placement_id=pid, kind="open", session="sess-0-abcdef")
    event(su, ad_id=ad_id, placement_id=pid, kind="open", session="sess-1-abcdef")
    event(su, ad_id=ad_id, placement_id=pid, kind="form_start", session="sess-0-abcdef")
    event(su, ad_id=ad_id, placement_id=pid, kind="lead_submitted", session="sess-0-abcdef")
    return adv, ad_id, pid


def test_funnel_function_matches_the_a6_report_exactly(su, portal_dsn):
    adv, _ad_id, pid = seed(su)
    h = new_session(su, adv)
    today = serving.today_ist()
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        row = conn.execute(
            "SELECT placement_id, eligible, served, measurable, viewable, opens, form_starts,"
            " verified_leads FROM portal.my_funnel(%s,%s,%s)",
            (h, today - timedelta(days=1), today),
        ).fetchone()
    ref = reporting.funnel(su, today - timedelta(days=1), today, advertiser_id=adv["id"])[0]
    assert row[0] == pid
    assert row[1:] == (ref["eligible"], ref["served"], ref["measurable"], ref["viewable"],
                       ref["open"], ref["form_start"], ref["verified_lead"])  # fmt: skip
    assert row[1:] == (12, 9, 5, 4, 2, 1, 1)  # separate counts, never merged


def test_funnel_page_shows_each_stage_separately_and_the_new_page_notice(su, make_client):
    adv, *_ = seed(su)
    client, _ = signed_in(make_client, adv)
    page = client.get("/advertiser/funnel").text
    for label in (
        "Eligible",
        "Served",
        "Measurable",
        "Viewable",
        "Opens",
        "Form starts",
        "Verified leads",
    ):
        assert label in page
    assert "New page: estimate unavailable" in page  # < 4 weeks of measured data


def test_estimate_appears_only_after_four_weeks_of_viewable_data(su, make_client):
    adv, ad_id, pid = seed(su)
    for i in range(3):  # old impressions put the page's first measurement 30 days back
        event(su, ad_id=ad_id, placement_id=pid, kind="impression", session=f"old-{i}-abcdefgh",
              minutes_ago=30 * 24 * 60 + i)  # fmt: skip
    client, _ = signed_in(make_client, adv)
    page = client.get("/advertiser/funnel").text
    assert "New page: estimate unavailable" not in page
    assert "viewable impressions per day" in page


def test_funnel_range_is_validated(su, make_client):
    adv, *_ = seed(su)
    client, _ = signed_in(make_client, adv)
    assert client.get("/advertiser/funnel?from=nope&to=2027-01-01").status_code == 400
    assert client.get("/advertiser/funnel?from=2027-01-10&to=2027-01-01").status_code == 400
    assert (
        client.get("/advertiser/funnel?from=2020-01-01&to=2027-01-01").status_code == 400
    )  # > 366 days
