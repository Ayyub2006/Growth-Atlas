# ruff: noqa: F811, F401
"""Plan 3 A4: pricing models are in the schema; only flat is enabled for the pilot."""

import psycopg
import pytest

from atlas_platform.ads import pricing
from tests.test_ads_delivery import make_line_item
from tests.test_ads_model import adb, advertiser, sp


def test_flat_is_the_default_and_needs_no_flag(adb):
    li = make_line_item(adb, advertiser(adb))
    row = adb.execute("SELECT pricing_model, rate_inr FROM ads.line_item WHERE id=%s", (li,))
    assert row.fetchone() == ("flat", None)
    make_line_item(adb, advertiser(adb, name="B"), pricing_model="flat", rate_inr=5000)


def test_all_variable_models_are_off_by_default(adb):
    flags = dict(adb.execute("SELECT name, enabled FROM ads.feature_flag").fetchall())
    assert flags == {"pricing_cpm": False, "pricing_cpc": False, "pricing_cpl": False}


@pytest.mark.parametrize("model", ["cpm", "cpc", "cpl"])
def test_variable_pricing_is_refused_until_its_flag_is_on(adb, model):
    adv = advertiser(adb)
    with pytest.raises(psycopg.errors.RaiseException, match="not enabled"), sp(adb):
        make_line_item(adb, adv, pricing_model=model, rate_inr=10)
    pricing.set_flag(adb, f"pricing_{model}", True, actor="nash")
    make_line_item(adb, adv, pricing_model=model, rate_inr=10)


def test_switching_an_existing_line_item_to_cpm_is_refused_while_off(adb):
    li = make_line_item(adb, advertiser(adb))
    with pytest.raises(psycopg.errors.RaiseException, match="not enabled"), sp(adb):
        adb.execute("UPDATE ads.line_item SET pricing_model='cpm', rate_inr=40 WHERE id=%s", (li,))


def test_unknown_model_and_negative_rate_are_refused(adb):
    adv = advertiser(adb)
    # the BEFORE trigger answers first for an unknown model; either way it never gets stored
    errs = (psycopg.errors.CheckViolation, psycopg.errors.RaiseException)
    with pytest.raises(errs), sp(adb):
        make_line_item(adb, adv, pricing_model="cpa")
    with pytest.raises(psycopg.errors.CheckViolation), sp(adb):
        make_line_item(adb, adv, rate_inr=-1)


def test_flag_changes_are_audited_and_need_an_actor(adb):
    pricing.set_flag(adb, "pricing_cpl", True, actor="nash")
    pricing.set_flag(adb, "pricing_cpl", False, actor="asha")
    rows = adb.execute(
        "SELECT action, actor, detail->>'flag', detail->>'enabled' FROM ads.audit_log "
        "WHERE scope='feature_flag' ORDER BY id"
    ).fetchall()
    assert rows == [
        ("flag", "nash", "pricing_cpl", "true"),
        ("flag", "asha", "pricing_cpl", "false"),
    ]
    with pytest.raises(psycopg.errors.RaiseException, match="actor"), sp(adb):
        pricing.set_flag(adb, "pricing_cpl", True, actor="")
    with pytest.raises(psycopg.errors.RaiseException, match="unknown"), sp(adb):
        pricing.set_flag(adb, "pricing_bitcoin", True, actor="nash")


def test_cost_arithmetic_per_model():
    flat = pricing.cost("flat", 7000, days=14, viewable=0, opens=0, leads=0)
    assert flat == 14000  # INR per week x weeks
    assert pricing.cost("cpm", 80, days=0, viewable=2500, opens=0, leads=0) == 200
    assert pricing.cost("cpc", 6, days=0, viewable=0, opens=50, leads=0) == 300
    assert pricing.cost("cpl", 400, days=0, viewable=0, opens=0, leads=3) == 1200
    assert pricing.cost("flat", None, days=14, viewable=1, opens=1, leads=1) is None


def test_cost_per_lead_is_flat_price_divided_by_verified_leads():
    assert pricing.cost_per_lead(14000, 4) == 3500
    assert pricing.cost_per_lead(14000, 0) is None  # no leads: no number, never a division by 0
    assert pricing.cost_per_lead(None, 4) is None
