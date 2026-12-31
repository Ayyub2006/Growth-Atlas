# ruff: noqa: F811, F401
"""Codex (4): a kill switch or pause stops serving on the NEXT request, on every worker, even
though each worker caches its candidate rows for 60 s. The real TTL is used here on purpose."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from atlas_platform.ads import policy, serving
from atlas_platform.api.app import create_app
from tests.test_ads_delivery import PAGE, live, make_line_item, view
from tests.test_ads_model import adb, advertiser, approve


@pytest.fixture
def workers(adb, monkeypatch):
    """Two API workers (two apps, each with its own in-process cache) on the same database."""
    monkeypatch.setattr(serving, "today_ist", lambda: date(2027, 1, 15))
    monkeypatch.setattr(serving, "now_epoch", lambda: 1_800_000_000)
    assert serving.CACHE_TTL_S == 60  # the real TTL: this test must not switch the cache off
    calls = {"n": 0}
    real = serving.fetch_candidates

    def counting(*a, **kw):
        calls["n"] += 1
        return real(*a, **kw)

    monkeypatch.setattr(serving, "fetch_candidates", counting)

    def factory():
        adb.execute("SET LOCAL ROLE atlas_public")
        try:
            yield adb
        finally:
            adb.execute("RESET ROLE")

    return [TestClient(create_app(conn_factory=factory)) for _ in range(2)], calls


def kinds(clients, sid="sess-0001"):
    return [view(c, sid=sid)[1]["strip"]["kind"] for c in clients]


def _kill(scope):
    def go(adb, adv, a, pid, li):
        target = {"ad": a, "advertiser": adv, "placement": pid, "line_item": li}[scope]
        policy.kill(adb, scope, target, True, reason="complaint", actor="nash")

    return go


def _pause(adb, adv, a, pid, li):
    adb.execute("UPDATE ads.placement SET paused=true WHERE id=%s", (pid,))


def _unapprove(adb, adv, a, pid, li):
    adb.execute("UPDATE ads.ad SET status='paused' WHERE id=%s", (a,))


@pytest.mark.parametrize(
    "stop",
    [_kill("ad"), _kill("advertiser"), _kill("placement"), _kill("line_item"), _pause, _unapprove],
    ids=["kill-ad", "kill-advertiser", "kill-placement", "kill-line-item", "pause", "unapprove"],
)
def test_a_kill_stops_serving_on_both_workers_on_the_next_request(adb, workers, stop):
    clients, calls = workers
    adv = advertiser(adb)
    li = make_line_item(adb, adv)
    a, pid = live(adb, adv, li=li)
    assert kinds(clients) == ["sponsored", "sponsored"]  # both caches are warm now
    assert calls["n"] == 2
    stop(adb, adv, a, pid, li)
    assert kinds(clients, sid="sess-0002") == ["house", "house"]
    assert calls["n"] == 2  # still the cached rows: the stop did not wait for the TTL
