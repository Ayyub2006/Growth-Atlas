# ruff: noqa: F811
"""Plan 3 A2: delivery engine. Pure decisions (reason codes) plus the HTTP path with sessions."""

import random
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from atlas_platform.ads import SLOTS, delivery, pacing, serving
from atlas_platform.ads import api as ads_api
from atlas_platform.api.app import create_app
from tests.test_ads_model import ad, adb, advertiser, approve, placement  # noqa: F401

NOW = 1_800_000_000  # 2027-01-15 13:30 IST (Friday), afternoon
PAGE = "gujarat/ahmedabad/bopal"


def cand(**kw):
    base = {
        "slot": "strip", "lane": 0, "share": 1, "placement_id": 1, "ad_id": 1,
        "advertiser_id": 1, "advertiser": "A", "category": None, "kind": "project",
        "headline": "h", "body": None, "image_url": None, "cta_url": "https://e.com/x",
        "rera_project_no": "R", "rera_agent_no": None, "creative_format": "text",
        "line_item_id": None, "priority": "standard", "freq_cap": 6, "impression_cap": None,
        "goal": None, "pacing": "even", "flight_lo": "2027-01-01", "flight_hi": "2027-02-01",
        "targeting": {}, "exclusions": {}, "killed": False,
    }  # fmt: skip
    base.update(kw)
    return base


def ctx(**kw):
    base = {"epoch": NOW, "device": "mobile", "ptype": None, "session": "s-1", "session_counts": {},
            "line_totals": {}}  # fmt: skip
    base.update(kw)
    return delivery.Ctx(**base)


def reasons(decision):
    return [(r.placement_id, r.reason) for r in decision.reasons]


def test_exactly_the_cap_then_capped():
    c = cand(freq_cap=6)
    five = delivery.decide_page([c], ctx(session_counts={1: 5}))
    six = delivery.decide_page([c], ctx(session_counts={1: 6}))
    assert five.chosen["strip"]["placement_id"] == 1
    assert six.chosen["strip"] is None and (1, "capped") in reasons(six)


def test_impression_cap_per_line_item_then_capped():
    c = cand(line_item_id=9, impression_cap=100)
    assert delivery.decide_page([c], ctx(line_totals={9: 99})).chosen["strip"]
    d = delivery.decide_page([c], ctx(line_totals={9: 100}))
    assert d.chosen["strip"] is None and (1, "capped") in reasons(d)


def test_no_session_means_no_frequency_cap_but_still_serves():
    d = delivery.decide_page([cand()], ctx(session=None, session_counts={1: 99}))
    assert d.chosen["strip"]["placement_id"] == 1


def test_targeting_device_daypart_and_property_type():
    t = cand(targeting={"devices": ["desktop"]})
    d = delivery.decide_page([t], ctx(device="mobile"))
    assert d.chosen["strip"] is None and (1, "not_eligible:targeting") in reasons(d)
    assert delivery.decide_page([t], ctx(device="desktop")).chosen["strip"]
    night = cand(targeting={"dayparts": ["night"]})  # 13:30 IST is afternoon
    assert delivery.decide_page([night], ctx()).chosen["strip"] is None
    assert delivery.decide_page([cand(targeting={"dayparts": ["afternoon"]})], ctx()).chosen[
        "strip"
    ]
    ptype = cand(targeting={"property_types": ["villa"]})
    assert delivery.decide_page([ptype], ctx(ptype=None)).chosen["strip"] is None
    assert delivery.decide_page([ptype], ctx(ptype="villa")).chosen["strip"]


def test_house_fallback_when_nothing_is_eligible():
    d = delivery.decide_page([], ctx())
    assert all(d.chosen[s] is None for s in SLOTS)
    assert [r.reason for r in d.reasons].count("fallback_house") == 5


def test_sponsorship_beats_standard_whatever_the_share():
    std = cand(placement_id=1, ad_id=1, advertiser_id=1, share=100, lane=0)
    spo = cand(placement_id=2, ad_id=2, advertiser_id=2, share=1, lane=1, priority="sponsorship")
    for epoch in range(NOW, NOW + 3000, 60):
        assert (
            delivery.decide_page([std, spo], ctx(epoch=epoch)).chosen["strip"]["placement_id"] == 2
        )


def test_same_advertiser_never_appears_twice_on_one_view():
    a = cand(slot="strip", placement_id=1, ad_id=1)
    b = cand(slot="band", placement_id=2, ad_id=2)  # same advertiser_id=1
    d = delivery.decide_page([a, b], ctx())
    assert d.chosen["strip"] and d.chosen["band"] is None
    assert (2, "excluded") in reasons(d)


def test_category_exclusion_keeps_competitors_apart_both_ways():
    a = cand(slot="strip", placement_id=1, advertiser_id=1, category="builder")
    b = cand(slot="band", placement_id=2, ad_id=2, advertiser_id=2, category="builder",
             exclusions={"categories": ["builder"]})  # fmt: skip
    d = delivery.decide_page([a, b], ctx())
    assert d.chosen["strip"] and d.chosen["band"] is None
    c = cand(slot="band", placement_id=3, ad_id=3, advertiser_id=3, category="broker")
    assert delivery.decide_page([a, c], ctx()).chosen["band"]  # different category is fine


def test_paused_by_the_clock_is_reported_as_paced():
    c = cand(line_item_id=9, goal=1000, flight_lo="2027-01-10", flight_hi="2027-01-20")
    ahead = delivery.decide_page([c], ctx(line_totals={9: 900}))
    assert ahead.chosen["strip"] is None and (1, "paced") in reasons(ahead)
    assert delivery.decide_page([c], ctx(line_totals={9: 100})).chosen["strip"]


def test_a_killed_candidate_is_reported_as_killed():
    d = delivery.decide_page([cand(killed=True)], ctx())
    assert d.chosen["strip"] is None and (1, "killed") in reasons(d)


def test_rotation_is_fair_by_share_chi_square_over_10k_serves():
    rng = random.Random(7)
    shares = {1: 3, 2: 1, 3: 2}
    options = [cand(placement_id=i, ad_id=i, advertiser_id=i, lane=i, share=s)
               for i, s in shares.items()]  # fmt: skip
    seen = dict.fromkeys(shares, 0)
    for _ in range(10_000):
        seen[delivery.pick(options, rng.randrange(0, 10**9) * 60)["placement_id"]] += 1
    total = sum(shares.values())
    chi2 = sum(
        (seen[i] - 10_000 * s / total) ** 2 / (10_000 * s / total) for i, s in shares.items()
    )
    assert chi2 < 9.21, (seen, chi2)  # df=2, p=0.01


def _ticks(options, n, key="", start=NOW):
    return [delivery.pick(options, start + k * 60, key)["placement_id"] for k in range(n)]


def _shares(seq, ids):
    return {i: seq.count(i) / len(seq) for i in ids}


def _windows(seq, size):
    return (seq[i : i + size] for i in range(0, len(seq) - size + 1, 25))


def _mix(*shares):
    return [cand(placement_id=i + 1, ad_id=i + 1, advertiser_id=i + 1, lane=i, share=s)
            for i, s in enumerate(shares)]  # fmt: skip


def test_consecutive_ticks_follow_the_weights_closely():
    seen = _ticks(_mix(3, 1), 400)
    assert abs(seen.count(1) - 300) <= 6 and abs(seen.count(2) - 100) <= 6


def test_equal_arms_interleave_so_every_window_is_within_45_to_55_percent():
    seq = _ticks(_mix(1, 1), 1000)
    runs = "".join(map(str, seq)).replace("12", "1 2").replace("21", "2 1").split()
    assert max(len(r) for r in runs) <= 3  # interleaved, never a multi-day block
    for window in _windows(seq, 288):  # a 24 h window at 5 min per view
        assert 0.45 <= _shares(window, (1,))[1] <= 0.55


def test_ten_to_one_arms_hold_91_to_9_within_3_points_in_every_window():
    seq = _ticks(_mix(10, 1), 1000)
    for window in _windows(seq, 288):
        got = _shares(window, (1, 2))
        assert abs(got[1] - 10 / 11) <= 0.03 and abs(got[2] - 1 / 11) <= 0.03
    assert max(len(run) for run in "".join(map(str, seq)).split("2")) <= 14  # never a long block


def test_three_candidate_mix_is_within_5_points_in_every_window():
    seq = _ticks(_mix(5, 3, 2), 1000)
    for window in _windows(seq, 288):
        got = _shares(window, (1, 2, 3))
        for i, want in zip((1, 2, 3), (0.5, 0.3, 0.2), strict=True):
            assert abs(got[i] - want) <= 0.05


def test_rotation_is_deterministic_under_replay_and_sessions_start_at_different_points():
    options = _mix(3, 2, 1)
    assert _ticks(options, 300, key="sess-0001") == _ticks(options, 300, key="sess-0001")
    assert _ticks(options, 300) == _ticks(options, 300)  # no session: still deterministic
    starts = {tuple(_ticks(options, 6, key=f"sess-{i:04d}")) for i in range(30)}
    assert len(starts) > 1  # sessions are decorrelated; each one is still a fair cycle
    for i in range(10):
        seq = _ticks(options, 600, key=f"sess-{i:04d}")
        got = [seq.count(k) for k in (1, 2, 3)]
        assert all(abs(g - want) <= 12 for g, want in zip(got, (300, 200, 100), strict=True))


# ---- pacing ------------------------------------------------------------------------------


def day(d, h=0):
    return datetime(2027, 1, d, h)


def test_even_pacing_half_the_flight_gives_about_half_the_goal():
    goal, lo, hi = 1000, date(2027, 1, 1), date(2027, 1, 11)  # 10 days
    delivered = 0
    for step in range(5 * 24):  # to the half-way point, 24 steps a day, plenty of demand
        now = day(1) + (day(2) - day(1)) * step / 24
        for _ in range(200):
            if pacing.allowed(delivered, goal, lo, hi, now):
                delivered += 1
    assert 425 <= delivered <= 575, delivered


def test_under_delivery_flag_at_more_than_20_percent_behind():
    lo, hi, now = date(2027, 1, 1), date(2027, 1, 11), day(6)  # half way, expected 500
    assert pacing.status(500, 1000, lo, hi, now) == "on_track"
    assert pacing.status(401, 1000, lo, hi, now) == "on_track"
    assert pacing.status(399, 1000, lo, hi, now) == "behind"
    assert pacing.status(700, 1000, lo, hi, now) == "ahead"
    assert pacing.status(0, 1000, lo, hi, day(1)) == "on_track"  # too early to judge


def test_pacing_asap_never_holds_back():
    lo, hi = date(2027, 1, 1), date(2027, 1, 11)
    assert pacing.allowed(900, 1000, lo, hi, day(2), mode="asap")


# ---- over HTTP ---------------------------------------------------------------------------


@pytest.fixture
def clock(monkeypatch):
    state = {"now": NOW}
    monkeypatch.setattr(serving, "now_epoch", lambda: state["now"])
    monkeypatch.setattr(serving, "today_ist", lambda: date(2027, 1, 15))
    monkeypatch.setattr(serving, "CACHE_TTL_S", 0)
    from atlas_platform.ads import events

    monkeypatch.setattr(events, "now_epoch", lambda: state["now"])
    return state


@pytest.fixture
def client(adb, clock):
    def factory():
        adb.execute("SET LOCAL ROLE atlas_public")
        try:
            yield adb
        finally:
            adb.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory))


def make_line_item(conn, adv, **cols):
    camp = conn.execute(
        "INSERT INTO ads.campaign (advertiser_id, name) VALUES (%s, 'c') RETURNING id", (adv,)
    ).fetchone()[0]
    cols = {"campaign_id": camp, "name": "li", "flight": "[2027-01-01,2027-02-01)", **cols}
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    cols_vals = tuple(cols.values())
    return conn.execute(
        f"INSERT INTO ads.line_item ({names}) VALUES ({marks}) RETURNING id", cols_vals
    ).fetchone()[0]


def live(conn, adv, *, slot="strip", lane=0, li=None, **adkw):
    a = ad(conn, adv, slot=slot, **adkw)
    approve(conn, a)
    pid = conn.execute(
        "INSERT INTO ads.placement (ad_id, page_path, slot, lane, during, line_item_id) "
        "VALUES (%s,%s,%s,%s,'[2026-12-01,2027-03-01)',%s) RETURNING id",
        (a, PAGE, slot, lane, li),
    ).fetchone()[0]
    return a, pid


def view(client, sid="sess-0001", **headers):
    h = {"x-atlas-session": sid, "user-agent": "Mozilla/5.0 (iPhone) Mobile Safari"} if sid else {}
    h.update(headers)
    r = client.get(f"/api/v1/pages/{PAGE}/ads", headers=h)
    slots = {s["slot"]: s for s in r.json()["slots"]}
    client.last_view = slots  # beacon() answers the view that was just rendered
    return r, slots


def beacon(client, pid, clock, sid="sess-0001", via=None):
    """The viewable-impression beacon for a rendered view (`via`, default: the latest view)."""
    slot = next(s for s in (via or client.last_view).values() if s.get("placement_id") == pid)
    body = {
        "session_id": sid, "page": PAGE, "slot": slot["slot"], "placement_id": pid,
        "issued_at": slot["issued_at"], "hold_id": slot["hold_id"],
        "view_token": slot["view_token"], "event": "impression",
        "visible_ms": 1500, "visible_ratio": 0.9,
    }  # fmt: skip
    ua = {"user-agent": "Mozilla/5.0 (iPhone) Mobile Safari"}
    return client.post("/api/v1/ads/events", json=body, headers=ua).json()["counted"]


def test_frequency_cap_holds_across_ten_page_views(adb, client, clock):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, freq_cap_per_day=6)
    _, pid = live(adb, adv, li=li)
    shown = 0
    for _ in range(10):
        _, s = view(client)
        if s["strip"]["kind"] == "sponsored":
            shown += 1
            assert beacon(client, pid, clock)
        clock["now"] += 61  # next minute: a new dedupe bucket
    assert shown == 6
    _, other = view(client, sid="sess-0002")
    assert other["strip"]["kind"] == "sponsored"  # the cap is per session


def test_dnt_and_gpc_keep_serving_with_a_per_tab_id_and_no_cookie(adb, client, clock):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, freq_cap_per_day=1)
    _, pid = live(adb, adv, li=li)
    view(client)
    assert beacon(client, pid, clock)
    clock["now"] += 61
    assert view(client)[1]["strip"]["kind"] == "house"  # the tab's cap is reached
    for header in ({"DNT": "1"}, {"Sec-GPC": "1"}):
        r, s = view(client, sid="tab-fresh-0001" + next(iter(header)), **header)
        assert s["strip"]["kind"] == "sponsored"  # a fresh tab id: serving continues
        assert r.headers["cache-control"] == "no-store" and "set-cookie" not in r.headers
    # the cap is counted per TAB id even under DNT: it is not a visitor identity
    _, again = view(client, DNT="1")
    assert again["strip"]["kind"] == "house"
    r, s = view(client, sid=None)  # no id at all: sessionless, uncapped, still serving
    assert s["strip"]["kind"] == "sponsored"


def test_two_visits_with_a_cap_of_one_show_the_ad_once(adb, client):
    """No beacon in between: the cap counts serves, reserved atomically at decision time."""
    adv = advertiser(adb)
    li = make_line_item(adb, adv, freq_cap_per_day=1)
    live(adb, adv, li=li)
    first = view(client)
    second = view(client)
    assert first[1]["strip"]["kind"] == "sponsored"
    assert second[1]["strip"]["kind"] == "house"
    assert first[0].headers["cache-control"] == second[0].headers["cache-control"] == "no-store"
    assert view(client, sid="sess-0002")[1]["strip"]["kind"] == "sponsored"  # per session


def test_a_hard_impression_cap_counts_serves_not_cached_totals(adb, client):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, impression_cap=3)
    live(adb, adv, li=li)
    kinds = [view(client, sid=f"sess-{i:04d}")[1]["strip"]["kind"] for i in range(5)]
    assert kinds == ["sponsored"] * 3 + ["house"] * 2


def test_ten_replayed_valid_beacons_give_one_measurable_and_one_impression(adb, client, clock):
    adv = advertiser(adb)
    _, pid = live(adb, adv)
    view(client)
    assert [beacon(client, pid, clock) for _ in range(10)].count(True) == 1
    ads_api.flush_app(client.app)
    rows = dict(
        adb.execute(
            "SELECT reason, sum(n) FROM ads.delivery_daily WHERE reason='measurable' GROUP BY 1"
        ).fetchall()
    )
    assert rows == {"measurable": 1}
    assert adb.execute("SELECT count(*) FROM ads.ad_event").fetchone() == (1,)
    clock["now"] += 61  # a new view a minute later is a new measurable attempt
    view(client)
    beacon(client, pid, clock)
    ads_api.flush_app(client.app)
    assert adb.execute(
        "SELECT sum(n) FROM ads.delivery_daily WHERE reason='measurable'"
    ).fetchone() == (2,)


def test_a_failed_reservation_falls_through_to_the_next_candidate():
    a = cand(placement_id=1, ad_id=1, advertiser_id=1, lane=0)
    b = cand(placement_id=2, ad_id=2, advertiser_id=2, lane=1)
    tried = []

    def reserve(c):
        tried.append(c["placement_id"])
        return len(tried) > 1  # whichever is offered first has just been used up elsewhere

    d = delivery.decide_page([a, b], ctx(epoch=NOW, session=None), reserve=reserve)
    first, second = tried
    assert d.chosen["strip"]["placement_id"] == second != first
    assert (first, "capped") in reasons(d) and (second, "served") in reasons(d)
    d = delivery.decide_page([a], ctx(epoch=NOW, session=None), reserve=lambda c: False)
    assert d.chosen["strip"] is None and (0, "fallback_house") in reasons(d)


def test_the_same_advertiser_is_not_served_twice_over_http(adb, client):
    adv = advertiser(adb)
    live(adb, adv, slot="strip")
    live(adb, adv, slot="band")
    _, s = view(client)
    assert (s["strip"]["kind"], s["band"]["kind"]) == ("sponsored", "house")


def test_priority_and_targeting_over_http(adb, client):
    a1, a2 = advertiser(adb, name="One"), advertiser(adb, name="Two")
    std = make_line_item(adb, a1)
    spo = make_line_item(adb, a2, priority="sponsorship", targeting='{"devices":["desktop"]}')
    live(adb, a1, li=std, lane=0)
    live(adb, a2, li=spo, lane=1)
    _, mobile = view(client)  # the sponsorship targets desktop only
    assert mobile["strip"]["advertiser"] == "One"
    _, desktop = view(client, **{"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome"})
    assert desktop["strip"]["advertiser"] == "Two"


def test_reason_codes_are_counted_and_flushed(adb, client):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, targeting='{"devices":["desktop"]}')
    _, pid = live(adb, adv, li=li)
    view(client)  # mobile: not eligible -> five house fallbacks
    log = client.app.state.delivery_log
    from atlas_platform.ads import api as ads_api

    assert ads_api.flush_app(client.app) >= 1
    rows = dict(
        adb.execute(
            "SELECT reason, sum(n) FROM ads.delivery_daily WHERE day='2027-01-15' GROUP BY 1"
        ).fetchall()
    )
    assert rows["not_eligible:targeting"] == 1 and rows["fallback_house"] == 5
    assert log.drain() == []  # flushed counts are not flushed twice
    assert pid  # the placement exists; its id is on the targeting row
    assert adb.execute(
        "SELECT placement_id FROM ads.delivery_daily WHERE reason='not_eligible:targeting'"
    ).fetchone() == (pid,)


def test_a_placement_cannot_use_another_advertisers_line_item(adb):
    import psycopg

    a1, a2 = advertiser(adb, name="One"), advertiser(adb, name="Two")
    li = make_line_item(adb, a2)
    x = ad(adb, a1)
    approve(adb, x)
    with pytest.raises(psycopg.errors.RaiseException, match="line item"), adb.transaction():
        adb.execute(
            "INSERT INTO ads.placement (ad_id, page_path, slot, during, line_item_id) "
            "VALUES (%s,'p','strip','[2027-01-01,2027-02-01)',%s)",
            (x, li),
        )


def test_huge_near_coprime_weights_pick_fast_without_materialising_anything():
    import time
    import tracemalloc

    options = _mix(100_001, 99_999)
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    t0 = time.perf_counter()
    for k in range(200):
        delivery.pick(options, NOW + k * 60, key="sess-0001")
    per_call = (time.perf_counter() - t0) / 200
    peak = tracemalloc.get_traced_memory()[1] - base
    tracemalloc.stop()
    assert per_call < 0.001 and peak < 1_000_000, (per_call, peak)
    seq = _ticks(options, 2000)  # and it is still fair: about half each
    assert abs(seq.count(1) - 1000) <= 40


def test_ten_thousand_distinct_weight_tuples_do_not_grow_memory():
    import tracemalloc

    rng = random.Random(3)
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    for k in range(10_000):
        options = _mix(rng.randrange(1, 200_000), rng.randrange(1, 200_000), rng.randrange(1, 50))
        delivery.pick(options, NOW + k * 60, key=f"sess-{k:04d}")
    growth = tracemalloc.get_traced_memory()[0] - base
    tracemalloc.stop()
    assert growth < 1_000_000, growth
