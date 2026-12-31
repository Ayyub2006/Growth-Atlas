# ruff: noqa: F811, F401
"""Plan 3 A3: creative policy, kill switches, audit log."""

import psycopg
import pytest

from atlas_platform.ads import api as ads_api
from atlas_platform.ads import policy
from tests.test_ads_delivery import (
    PAGE,
    beacon,
    client,
    clock,
    live,
    make_line_item,
    view,
)
from tests.test_ads_model import ad, adb, advertiser, approve, sp


@pytest.mark.parametrize(
    "text",
    [
        "Guaranteed returns of 20% a year",
        "GUARANTEED RETURN on your plot",
        "Assured returns for 5 years",
        "100% risk free investment",
        "Double your money in two years",
        "Sure-shot profit in Bopal",
        "No risk, high appreciation",
    ],
)
def test_banned_claims_in_headline_or_body_block_approval(adb, text):
    adv = advertiser(adb)
    for field in ("headline", "body"):
        kw = {field: text[:60] if field == "headline" else text}
        a = ad(adb, adv, **kw)
        with pytest.raises(psycopg.errors.RaiseException, match="policy"), sp(adb):
            approve(adb, a)
        assert adb.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "draft"


def test_clean_creative_is_approved_and_python_wrapper_agrees(adb):
    a = ad(adb, advertiser(adb), headline="2 BHK near the lake", body="RERA registered project")
    approve(adb, a)
    assert policy.violations(adb, "2 BHK near the lake", "RERA registered project") == []
    found = policy.violations(adb, "Guaranteed returns", None)
    assert found and "guaranteed returns" in found[0].lower()


def test_inserting_a_banned_ad_as_approved_is_refused_too(adb):
    with pytest.raises(psycopg.errors.RaiseException, match="policy"), sp(adb):
        ad(adb, advertiser(adb), headline="Assured returns", status="approved")


SCOPES = ("ad", "advertiser", "placement", "line_item")


def _kill_target(adb, scope, adv, a, pid, li):
    return {"ad": a, "advertiser": adv, "placement": pid, "line_item": li}[scope]


@pytest.mark.parametrize("scope", SCOPES)
def test_kill_switch_stops_serving_and_counting_and_unkill_restores(adb, client, clock, scope):
    adv = advertiser(adb)
    li = make_line_item(adb, adv)
    a, pid = live(adb, adv, li=li)
    target = _kill_target(adb, scope, adv, a, pid, li)
    _, before = view(client)
    assert before["strip"]["kind"] == "sponsored"
    policy.kill(adb, scope, target, True, reason="complaint #1", actor="nash")
    assert view(client)[1]["strip"]["kind"] == "house"
    assert beacon(client, pid, clock, via=before) is False  # a valid hold, but the ad is killed
    ads_api.flush_app(client.app)
    got = adb.execute(
        "SELECT sum(n) FROM ads.delivery_daily WHERE reason='killed' AND placement_id=%s", (pid,)
    ).fetchone()[0]
    assert got == 1
    policy.kill(adb, scope, target, False, reason="resolved", actor="nash")
    assert view(client)[1]["strip"]["kind"] == "sponsored"
    assert (
        beacon(client, pid, clock) is True
    )  # the killed beacon left its hold usable? no: new view


def test_every_kill_and_unkill_is_audited_with_actor_and_reason(adb):
    adv = advertiser(adb)
    a, _ = live(adb, adv)
    policy.kill(adb, "ad", a, True, reason="misleading claim", actor="nash")
    policy.kill(adb, "ad", a, False, reason="fixed", actor="asha")
    rows = adb.execute(
        "SELECT action, scope, target_id, actor, detail->>'reason' FROM ads.audit_log "
        "WHERE scope='ad' AND target_id=%s ORDER BY id",
        (a,),
    ).fetchall()
    assert rows == [
        ("kill", "ad", a, "nash", "misleading claim"),
        ("unkill", "ad", a, "asha", "fixed"),
    ]


def test_a_kill_without_an_actor_is_refused(adb):
    a, _ = live(adb, advertiser(adb))
    with pytest.raises(psycopg.errors.RaiseException, match="actor"), sp(adb):
        adb.execute("UPDATE ads.ad SET killed_at = now() WHERE id=%s", (a,))
    with pytest.raises(psycopg.errors.RaiseException, match="actor"), sp(adb):
        policy.kill(adb, "ad", a, True, reason="x", actor="")


def test_unknown_kill_scope_is_refused(adb):
    with pytest.raises(psycopg.errors.RaiseException, match="scope"), sp(adb):
        adb.execute("SELECT ads.set_kill('users', 1, true, 'x', 'nash')")


def test_approval_status_changes_keep_their_audit_trail(adb):
    a = ad(adb, advertiser(adb))
    approve(adb, a)
    assert adb.execute(
        "SELECT count(*) FROM ads.ad_approval_log WHERE ad_id=%s AND to_status='approved'", (a,)
    ).fetchone() == (1,)
