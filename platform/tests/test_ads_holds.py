# ruff: noqa: F811, F401, RUF059
"""Codex: non-views cannot burn a cap; a view is a short-lived HOLD, committed by a viewable beacon."""

import pytest

from atlas_platform.ads import api as ads_api
from atlas_platform.ads import reporting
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
from tests.test_ads_model import ad, adb, advertiser, approve

BOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
PHONE = "Mozilla/5.0 (iPhone) Mobile Safari"


def served(conn, li):
    return conn.execute(
        "SELECT coalesce(max(served), 0) FROM ads.line_item_served WHERE line_item_id=%s", (li,)
    ).fetchone()[0]


def holds(conn, li=None):
    """Every hold row (consumed and expired ones stay for the report until the job purges them)."""
    return conn.execute("SELECT count(*) FROM ads.serve_hold").fetchone()[0]


def live_holds(conn):
    """Holds that can still be consumed or count against a cap."""
    return conn.execute(
        "SELECT count(*) FROM ads.serve_hold WHERE consumed_at IS NULL AND expires_at > now()"
    ).fetchone()[0]


def capped_item(adb, cap=1, **li_kw):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, impression_cap=cap, **li_kw)
    _, pid = live(adb, adv, li=li)
    return li, pid


def expire_holds(conn):
    conn.execute("UPDATE ads.serve_hold SET expires_at = now() - interval '1 second'")


def test_a_hundred_bot_gets_leave_the_cap_untouched_for_a_real_visitor(adb, client):
    li, _ = capped_item(adb, cap=1)
    for i in range(100):
        headers = {"user-agent": BOT, "x-atlas-session": f"bot-sess-{i:04d}"}
        r = client.get(f"/api/v1/pages/{PAGE}/ads", headers=headers)
        assert r.status_code == 200 and {s["kind"] for s in r.json()["slots"]} == {"house"}
    assert holds(adb) == 0 and served(adb, li) == 0
    _, s = view(client, sid="real-visit-1")
    assert s["strip"]["kind"] == "sponsored"  # paid delivery is still available


@pytest.mark.parametrize("header", ["Purpose", "Sec-Purpose"])
def test_prefetch_requests_get_house_ads_and_no_hold(adb, client, header):
    capped_item(adb)
    r = client.get(
        f"/api/v1/pages/{PAGE}/ads",
        headers={"user-agent": PHONE, "x-atlas-session": "prefetch-01", header: "prefetch"},
    )
    assert {s["kind"] for s in r.json()["slots"]} == {"house"} and holds(adb) == 0


def test_a_burst_from_one_ip_is_throttled_then_recovers(adb, client, clock, monkeypatch):
    live(adb, advertiser(adb))
    monkeypatch.setattr(ads_api, "client_ip", lambda request: request.headers["x-test-ip"])

    def hit(ip, sid):
        r = client.get(
            f"/api/v1/pages/{PAGE}/ads",
            headers={"user-agent": PHONE, "x-test-ip": ip, "x-atlas-session": sid},
        )
        return r.json()["slots"][0]["kind"]

    kinds = [hit("10.0.0.1", f"sess-{i:05d}") for i in range(35)]  # a new session every time
    assert kinds[:30] == ["sponsored"] * 30 and kinds[30:] == ["house"] * 5
    assert hit("10.0.0.2", "sess-other1") == "sponsored"  # other IPs are unaffected
    clock["now"] += 61
    assert hit("10.0.0.1", "sess-later1") == "sponsored"  # a new minute


def test_a_burst_from_one_session_is_throttled_across_ips(adb, client, monkeypatch):
    adv = advertiser(adb)
    live(
        adb, adv, li=make_line_item(adb, adv, freq_cap_per_day=None)
    )  # no frequency cap in the way
    n = iter(range(10_000))
    monkeypatch.setattr(
        ads_api, "client_ip", lambda request: f"10.1.{next(n) // 250}.{next(n) % 250}"
    )
    kinds = [view(client, sid="sess-same-one")[1]["strip"]["kind"] for _ in range(35)]
    assert kinds.count("sponsored") == 30 and kinds[30:] == ["house"] * 5


def test_a_hold_without_a_beacon_expires_and_frees_the_unit(adb, client):
    li, _ = capped_item(adb, cap=1)
    assert view(client, sid="visitor-aaa")[1]["strip"]["kind"] == "sponsored"
    assert holds(adb) == 1
    assert view(client, sid="visitor-bbb")[1]["strip"]["kind"] == "house"  # the unit is held
    expire_holds(adb)
    assert view(client, sid="visitor-bbb")[1]["strip"]["kind"] == "sponsored"  # it came back
    assert served(adb, li) == 0  # nothing was ever committed


def test_hold_then_view_commits_exactly_once(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    view(client, sid="sess-0001")
    assert holds(adb) == 1 and served(adb, li) == 0
    assert beacon(client, pid, clock, sid="sess-0001") is True
    assert live_holds(adb) == 0 and served(adb, li) == 1  # hold consumed, counter committed
    assert beacon(client, pid, clock, sid="sess-0001") is False  # replay of the same view
    clock["now"] += 61
    view(client, sid="sess-0001")  # a second real view takes its own hold
    assert beacon(client, pid, clock, sid="sess-0001") is True
    assert served(adb, li) == 2 and live_holds(adb) == 0


def test_the_hard_cap_is_enforced_where_impressions_are_counted(adb, client, clock):
    li, pid = capped_item(adb, cap=2)
    _, a_view = view(client, sid="visitor-aaa")
    _, b_view = view(client, sid="visitor-bbb")  # two live holds, both within the cap of 2
    adb.execute("UPDATE ads.line_item SET impression_cap=1 WHERE id=%s", (li,))  # then it shrinks
    assert beacon(client, pid, clock, sid="visitor-aaa", via=a_view) is True
    assert beacon(client, pid, clock, sid="visitor-bbb", via=b_view) is False  # over the cap
    assert served(adb, li) == 1
    assert adb.execute("SELECT count(*) FROM ads.ad_event").fetchone() == (1,)


def test_a_beacon_after_its_hold_expired_counts_nothing(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    view(client, sid="visitor-aaa")
    expire_holds(adb)
    assert beacon(client, pid, clock, sid="visitor-aaa") is False
    assert served(adb, li) == 0


def test_frequency_cap_counts_live_holds_provisionally_and_commits_permanently(adb, client, clock):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, freq_cap_per_day=1)
    _, pid = live(adb, adv, li=li)
    assert view(client, sid="sess-0001")[1]["strip"]["kind"] == "sponsored"
    assert view(client, sid="sess-0001")[1]["strip"]["kind"] == "house"  # the live hold counts
    expire_holds(adb)
    assert (
        view(client, sid="sess-0001")[1]["strip"]["kind"] == "sponsored"
    )  # it never became a view
    assert beacon(client, pid, clock, sid="sess-0001") is True
    expire_holds(adb)
    assert view(client, sid="sess-0001")[1]["strip"]["kind"] == "house"  # a committed view stays


def test_reserved_committed_and_measurable_are_reported_separately(adb, client, clock):
    li, pid = capped_item(adb, cap=10)
    view(client, sid="sess-0001")
    view(client, sid="sess-0002")
    beacon(client, pid, clock, sid="sess-0001")
    ads_api.flush_app(client.app)
    row = {
        r["placement_id"]: r
        for r in reporting.funnel(
            adb,
            __import__("datetime").date(2027, 1, 15),
            __import__("datetime").date(2027, 1, 15),
            now=NOW,
        )
    }[pid]
    assert (row["reserved"], row["measurable"], row["committed"], row["viewable"]) == (2, 1, 1, 1)
    assert row["served"] == 2


def test_the_ads_job_purges_long_expired_holds(adb, client):
    from atlas_platform.ads import maint

    capped_item(adb, cap=3)
    view(client, sid="sess-0001")
    adb.execute("UPDATE ads.serve_hold SET expires_at = now() - interval '2 hours'")
    assert maint.run_once(adb)["holds_purged"] == 1


@pytest.mark.parametrize("with_line_item", [True, False])
@pytest.mark.parametrize("opt_out", [{"DNT": "1"}, {"Sec-GPC": "1"}, {}])
def test_sessionless_views_still_count_when_the_beacon_arrives(
    adb, client, clock, with_line_item, opt_out
):
    adv = advertiser(adb)
    li = make_line_item(adb, adv, impression_cap=5) if with_line_item else None
    _, pid = live(adb, adv, li=li)
    r, slots = view(client, sid=None, **opt_out)
    assert slots["strip"]["kind"] == "sponsored"
    assert beacon(client, pid, clock, sid="random-view-1") is True  # the beacon has its own id
    assert adb.execute("SELECT count(*) FROM ads.ad_event").fetchone() == (1,)
    assert live_holds(adb) == 0  # the sessionless hold (if any) was committed by that beacon
    if li:
        assert served(adb, li) == 1


def test_dnt_tab_id_flow_holds_then_commits_exactly_once(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    tab = "tab-dnt-0001"
    _, s = view(client, sid=tab, DNT="1")
    assert s["strip"]["kind"] == "sponsored"
    assert adb.execute("SELECT session_id FROM ads.serve_hold").fetchone() == (tab,)
    assert beacon(client, pid, clock, sid=tab) is True
    assert beacon(client, pid, clock, sid=tab) is False  # replay
    assert live_holds(adb) == 0 and served(adb, li) == 1


def test_a_missing_or_null_session_id_is_refused_cleanly(adb, client, clock):
    li, pid = capped_item(adb, cap=5)
    good = {
        "page": PAGE, "slot": "strip", "placement_id": pid, "issued_at": NOW,
        "hold_id": "0" * 32, "view_token": "0" * 64, "event": "impression", "visible_ms": 2000, "visible_ratio": 0.9,
    }  # fmt: skip
    for body in (good, {**good, "session_id": None}, {**good, "session_id": ""}):
        r = client.post("/api/v1/ads/events", json=body, headers={"user-agent": PHONE})
        assert r.status_code == 422
    assert adb.execute(
        "SELECT ads.record_event(NULL, %s, 'strip', %s, 'impression', now(), 2000, 0.9, 'x', "
        "'2027-01-15', %s)",
        (PAGE, pid, "0" * 32),
    ).fetchone() == (False,)  # the database refuses it without aborting the transaction
    adb.execute("SELECT 1")  # still usable
