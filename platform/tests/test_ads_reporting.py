# ruff: noqa: F811, F401, RUF059
"""Plan 3 A6: reporting. Each stage of the funnel is its own count; nothing is blended."""

from datetime import date
from decimal import Decimal

import pytest

from atlas_platform.ads import api as ads_api
from atlas_platform.ads import events, pricing, reporting
from tests.test_ads_delivery import (
    NOW,
    PAGE,
    beacon,
    client,
    clock,
    live,
    make_line_item,
    view,
)
from tests.test_ads_model import ad, adb, advertiser, approve, new_hold

DAY = date(2027, 1, 15)


def rows_for(conn, **kw):
    return {r["placement_id"]: r for r in reporting.funnel(conn, DAY, DAY, now=NOW, **kw)}


def funnel_run(adb, client, clock, adv=None):
    """One session: a view, a viewable impression, an open, a form start and a verified lead."""
    adv = adv or advertiser(adb)
    li = make_line_item(adb, adv, pricing_model="flat", rate_inr=7000)
    _, pid = live(adb, adv, li=li)
    view(client)
    hold = client.last_view["strip"]["hold_id"]
    assert beacon(client, pid, clock)
    for ev in ("open", "form_start"):
        events.record(
            adb,
            events.Beacon(
                session_id="sess-0001",
                page=PAGE,
                slot="strip",
                placement_id=pid,
                issued_at=NOW,
                hold_id=hold,
                view_token="0" * 64,
                event=ev,
            ),
            now=NOW,
        )
    events.record_verified_lead(adb, pid, 501, now=NOW)
    ads_api.flush_app(client.app)
    return adv, li, pid


def test_every_funnel_stage_is_a_separate_count(adb, client, clock):
    _, _, pid = funnel_run(adb, client, clock)
    r = rows_for(adb)[pid]
    got = {k: r[k] for k in ("eligible", "served", "measurable", "viewable", "open",
                              "form_start", "verified_lead")}  # fmt: skip
    want = ("eligible", "served", "measurable", "viewable", "open", "form_start", "verified_lead")
    assert got == dict.fromkeys(want, 1)
    assert r["ctr"] == 1.0  # opens / viewable impressions


def test_eligible_counts_candidates_that_lost_the_rotation_too(adb, client, clock):
    a, b = advertiser(adb, name="One"), advertiser(adb, name="Two")
    _, p1 = live(adb, a, lane=0)
    _, p2 = live(adb, b, lane=1)
    view(client)
    ads_api.flush_app(client.app)
    rows = rows_for(adb)
    assert rows[p1]["eligible"] == rows[p2]["eligible"] == 1
    assert rows[p1]["served"] + rows[p2]["served"] == 1


def test_every_row_is_labelled_client_reported_viewability(adb, client, clock):
    funnel_run(adb, client, clock)
    assert all(r["pilot_client_reported_viewability"] is True for r in rows_for(adb).values())


def test_cost_per_lead_is_the_flat_price_divided_by_verified_leads(adb, client, clock):
    _, _, pid = funnel_run(adb, client, clock)
    events.record_verified_lead(adb, pid, 502, now=NOW)
    r = rows_for(adb)[pid]
    assert r["verified_lead"] == 2
    # 7000 INR a week over the one day in range = 1000; two leads = 500 each
    assert float(r["cost_inr"]) == pytest.approx(1000.0)
    assert float(r["cost_per_lead_inr"]) == pytest.approx(500.0)


def test_no_leads_means_no_cost_per_lead_not_a_division_by_zero(adb, client, clock):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, rate_inr=7000)
    _, pid = live(adb, adv, li=li)
    assert rows_for(adb)[pid]["cost_per_lead_inr"] is None


def test_an_advertiser_only_sees_its_own_rows(adb, client, clock):
    a, b = advertiser(adb, name="One"), advertiser(adb, name="Two")
    _, p1 = live(adb, a, lane=0)
    _, p2 = live(adb, b, lane=1)
    assert set(rows_for(adb, advertiser_id=a)) == {p1}
    assert set(rows_for(adb, advertiser_id=b)) == {p2}
    assert set(rows_for(adb)) == {p1, p2}


def test_under_delivery_is_flagged_when_more_than_20_percent_behind(adb, client, clock):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, goal_impressions=1000, flight="[2027-01-10,2027-01-20)")
    _, pid = live(adb, adv, li=li)
    r = rows_for(adb)[pid]
    assert r["pacing_status"] == "behind" and r["under_delivering"] is True
    assert r["expected_to_date"] > 500  # 5.5 of 10 days gone


def test_a_placement_without_a_goal_has_no_pacing_status(adb, client, clock):
    _, pid = live(adb, advertiser(adb))
    r = rows_for(adb)[pid]
    assert r["pacing_status"] is None and r["under_delivering"] is False


def test_no_forecast_before_four_weeks_of_viewable_data(adb, client, clock):
    adv = advertiser(adb)
    _, pid = live(adb, adv)
    assert reporting.forecast_viewable_per_day(adb, PAGE, DAY) is None  # no data at all
    for days_ago in range(27):  # 27 days of data: still not enough
        _viewable(adb, pid, NOW - days_ago * 86400)
    assert reporting.forecast_viewable_per_day(adb, PAGE, DAY) is None
    _viewable(adb, pid, NOW - 28 * 86400)  # the first viewable day is now 28 days old
    got = reporting.forecast_viewable_per_day(adb, PAGE, DAY)
    # the window is the last 28 days (today and the 27 before): 27 of the 28 events fall inside
    assert got == pytest.approx(27 / 28)


def _viewable(conn, pid, at):
    b = events.Beacon(
        session_id="sess-0001", page=PAGE, slot="strip", placement_id=pid, issued_at=at,
        view_token="0" * 64, event="impression", visible_ms=2000, visible_ratio=0.9,
        hold_id=new_hold(conn, pid, session="sess-0001", state="fresh"),
    )  # fmt: skip
    assert events.record(conn, b, now=at)


def test_csv_export_has_every_column_and_neutralises_formulas(adb, client, clock):
    adv = advertiser(adb, name="=HYPERLINK(evil)")
    live(adb, adv)
    out = reporting.to_csv(list(rows_for(adb).values()))
    header, line = out.strip().splitlines()[:2]
    assert header.split(",")[:3] == ["day_from", "day_to", "page_path"]
    assert "pilot_client_reported_viewability" in header
    assert "'=HYPERLINK(evil)" in line and ",=HYPERLINK" not in line


# ---- Codex: a flat charge belongs to the LINE ITEM, allocated across its placements ----------


def two_placements(adb, ab=False, extra=0):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, pricing_model="flat", rate_inr=7000)
    if ab:  # two arms of one booking on ONE slot
        pids = [live(adb, adv, slot="strip", li=li, lane=lane)[1] for lane in (0, 1)]
        for pid, label in zip(pids, "AB", strict=True):
            adb.execute("UPDATE ads.placement SET arm=%s WHERE id=%s", (label, pid))
        return adv, li, pids
    slots = ("strip", "band", "feature")[: 2 + extra]
    return adv, li, [live(adb, adv, slot=slot, li=li, lane=0)[1] for slot in slots]


def _viewable_n(adb, pid, n, slot="strip"):
    for i in range(n):
        b = events.Beacon(
            session_id=f"sess-{pid:03d}{i:03d}", page=PAGE, slot=slot, placement_id=pid,
            issued_at=NOW, view_token="0" * 64, event="impression", visible_ms=2000,
            hold_id=new_hold(adb, pid, session=f"sess-{pid:03d}{i:03d}"),
            visible_ratio=0.9,
        )  # fmt: skip
        events.record(adb, b, now=NOW)


def _slot_of(adb, pid):
    return adb.execute("SELECT slot FROM ads.placement WHERE id=%s", (pid,)).fetchone()[0]


def test_a_line_item_on_two_placements_is_charged_once_and_allocated_by_viewable(adb):
    _, li, (p1, p2) = two_placements(adb)
    _viewable_n(adb, p1, 3, _slot_of(adb, p1))
    _viewable_n(adb, p2, 1, _slot_of(adb, p2))
    rows = rows_for(adb)
    assert float(rows[p1]["line_item_cost_inr"]) == float(rows[p2]["line_item_cost_inr"]) == 1000.0
    assert (float(rows[p1]["cost_inr"]), float(rows[p2]["cost_inr"])) == (750.0, 250.0)
    assert sum(float(r["cost_inr"]) for r in rows.values()) == 1000.0


def test_the_summed_csv_equals_the_line_item_charge_to_the_paisa(adb):
    _, li, pids = two_placements(adb, extra=1)  # three placements: 1000 does not split evenly
    rows = list(rows_for(adb).values())
    costs = [r["cost_inr"] for r in rows]
    assert sorted(costs, reverse=True) == [Decimal("333.34"), Decimal("333.33"), Decimal("333.33")]
    out = reporting.to_csv(rows).strip().splitlines()
    header = out[0].split(",")
    col = header.index("cost_inr")
    assert sum(Decimal(line.split(",")[col]) for line in out[1:]) == Decimal("1000.00")


def test_two_ab_arms_of_one_booking_also_sum_to_one_charge(adb):
    _, li, (a, b) = two_placements(adb, ab=True)
    rows = rows_for(adb)
    assert sum(r["cost_inr"] for r in rows.values()) == Decimal("1000.00")
    assert {r["cost_inr"] for r in rows.values()} == {Decimal("500.00")}  # nothing viewed: equal


def test_allocation_is_largest_remainder_and_exact():
    got = reporting.allocate(Decimal("100.00"), {1: 1, 2: 1, 3: 1})
    assert got == {1: Decimal("33.34"), 2: Decimal("33.33"), 3: Decimal("33.33")}
    got = reporting.allocate(Decimal("0.05"), {1: 3, 2: 3, 3: 4})
    assert sum(got.values()) == Decimal("0.05") and got[3] >= got[1]
    assert reporting.allocate(Decimal("10.00"), {1: 0, 2: 0}) == {
        1: Decimal("5.00"),
        2: Decimal("5.00"),
    }
    assert reporting.allocate(None, {1: 1}) == {1: None}


def test_cpm_cost_is_computed_on_the_line_item_totals_then_allocated(adb):
    pricing.set_flag(adb, "pricing_cpm", True, actor="nash")
    adv = advertiser(adb)
    li = make_line_item(adb, adv, pricing_model="cpm", rate_inr=100)  # INR per 1000 viewable
    p1 = live(adb, adv, slot="strip", li=li)[1]
    p2 = live(adb, adv, slot="band", li=li)[1]
    _viewable_n(adb, p1, 30, "strip")
    _viewable_n(adb, p2, 10, "band")
    rows = rows_for(adb)
    assert rows[p1]["line_item_cost_inr"] == Decimal("4.00")  # 40 viewable x 100 / 1000
    assert (rows[p1]["cost_inr"], rows[p2]["cost_inr"]) == (Decimal("3.00"), Decimal("1.00"))
