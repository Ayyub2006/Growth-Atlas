# ruff: noqa: F811
"""Plan 3 Task 2: serving. The ad server may be wrong or down; the page must not notice."""

from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform.ads import serving, tokens
from atlas_platform.api.app import create_app
from tests.test_ads_model import ad, adb, advertiser, approve, placement  # noqa: F401

PAGE = "gujarat/ahmedabad/bopal"
SLOTS = ["strip", "feature", "band", "card1", "card2"]
TODAY = date(2027, 1, 10)


@pytest.fixture
def client(adb, monkeypatch):
    monkeypatch.setattr(serving, "today_ist", lambda: TODAY)
    monkeypatch.setattr(serving, "CACHE_TTL_S", 0)  # off unless a test turns it on

    def factory():
        adb.execute("SET LOCAL ROLE atlas_public")
        try:
            yield adb
        finally:
            adb.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory))


def get(client, page=PAGE, **kw):
    return client.get(f"/api/v1/pages/{page}/ads", **kw)


def by_slot(resp):
    return {s["slot"]: s for s in resp.json()["slots"]}


def live_ad(conn, adv, slot="strip", during="[2027-01-01,2027-02-01)", lane=0, **kw):
    a = ad(conn, adv, slot=slot, **kw)
    approve(conn, a)
    placement(conn, a, slot=slot, during=during, lane=lane)
    return a


def test_empty_page_returns_five_house_placeholders(client):
    r = get(client)
    assert r.status_code == 200
    assert [s["slot"] for s in r.json()["slots"]] == SLOTS
    assert all(s == {"slot": s["slot"], "kind": "house"} for s in r.json()["slots"])


def test_a_live_placement_is_served_in_its_slot_only(adb, client):
    a = live_ad(adb, advertiser(adb), headline="Sky Villas")
    s = by_slot(get(client))
    assert s["strip"]["kind"] == "sponsored" and s["strip"]["ad_id"] == a
    assert s["strip"]["headline"] == "Sky Villas"
    assert s["strip"]["advertiser"] == "Acme Builders"
    assert s["band"] == {"slot": "band", "kind": "house"}


def test_expired_and_future_placements_are_not_served(adb, client):
    adv = advertiser(adb)
    live_ad(adb, adv, during="[2026-12-01,2027-01-10)")  # ends the day before TODAY
    live_ad(adb, adv, slot="band", during="[2027-01-11,2027-02-01)")  # starts tomorrow
    s = by_slot(get(client))
    assert s["strip"]["kind"] == "house" and s["band"]["kind"] == "house"


def test_other_pages_placements_are_not_served(adb, client):
    live_ad(adb, advertiser(adb))
    assert by_slot(get(client, "gujarat/ahmedabad/satellite"))["strip"]["kind"] == "house"


def test_an_ad_that_lost_approval_or_verification_is_not_served(adb, client):
    adv = advertiser(adb)
    a = live_ad(adb, adv)
    adb.execute("UPDATE ads.ad SET status='paused' WHERE id=%s", (a,))
    assert by_slot(get(client))["strip"]["kind"] == "house"
    adb.execute("UPDATE ads.ad SET status='approved' WHERE id=%s", (a,))
    assert by_slot(get(client))["strip"]["kind"] == "sponsored"
    # the GujRERA row disappears (re-import): verification is checked live, not only at approval
    adb.execute("ALTER TABLE ads.ad DISABLE TRIGGER USER")
    adb.execute("UPDATE ads.ad SET rera_project_no='PR/GJ/404' WHERE id=%s", (a,))
    adb.execute("ALTER TABLE ads.ad ENABLE TRIGGER USER")
    assert by_slot(get(client))["strip"]["kind"] == "house"


def test_two_advertisers_on_one_slot_rotate_by_share(adb, client, monkeypatch):
    adv = advertiser(adb)
    a = live_ad(adb, adv, lane=0)
    b = live_ad(adb, adv, lane=1)
    adb.execute("UPDATE ads.placement SET share=3 WHERE ad_id=%s", (a,))
    seen = []
    for tick in range(80):  # one rotation tick (a minute) per request
        monkeypatch.setattr(serving, "now_epoch", lambda t=tick: t * serving.ROTATION_S)
        seen.append(by_slot(get(client))["strip"]["ad_id"])
    assert set(seen) == {a, b}
    assert 54 <= seen.count(a) <= 66  # 3 parts of 4, interleaved rather than in blocks
    assert max(len(run) for run in "".join("a" if x == a else "b" for x in seen).split("b")) <= 6


def test_each_sponsored_slot_carries_a_verifiable_view_token(adb, client, monkeypatch):
    monkeypatch.setattr(serving, "now_epoch", lambda: 1_800_000_123)
    live_ad(adb, advertiser(adb))
    slot = by_slot(get(client))["strip"]
    assert slot["issued_at"] == 1_800_000_120  # rounded to the minute: stable ETag and CDN copy
    assert tokens.verify(
        slot["placement_id"],
        PAGE,
        "strip",
        slot["issued_at"],
        slot["hold_id"],
        slot["view_token"],
        now=1_800_000_123,
    )
    assert "view_token" not in by_slot(get(client))["band"]


def test_a_paused_placement_is_not_served(adb, client):
    a = live_ad(adb, advertiser(adb))
    adb.execute("UPDATE ads.placement SET paused=true WHERE ad_id=%s", (a,))
    assert by_slot(get(client))["strip"]["kind"] == "house"


def test_without_a_token_key_sponsored_slots_degrade_to_house(adb, client, monkeypatch):
    live_ad(adb, advertiser(adb))
    monkeypatch.delenv("ATLAS_AD_TOKEN_KEY")
    r = get(client)
    assert r.status_code == 200 and by_slot(r)["strip"]["kind"] == "house"


def test_decision_responses_are_never_cached_by_the_browser_or_a_cdn(client):
    r = get(client)
    assert r.headers["cache-control"] == "no-store"
    assert "etag" not in r.headers
    again = get(client, headers={"If-None-Match": "*"})
    assert again.status_code == 200 and again.content  # caps and pacing are per view: no 304


def test_response_is_served_from_a_60s_cache(adb, client, monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(serving, "CACHE_TTL_S", 60)
    monkeypatch.setattr(serving, "monotonic", lambda: clock["t"])
    assert by_slot(get(client))["strip"]["kind"] == "house"
    live_ad(adb, advertiser(adb))
    assert by_slot(get(client))["strip"]["kind"] == "house"  # still cached
    clock["t"] += 61
    assert by_slot(get(client))["strip"]["kind"] == "sponsored"


def test_ad_server_failure_returns_house_placeholders_with_200(adb, client, monkeypatch):
    def boom(*a, **kw):
        raise psycopg.errors.UndefinedTable("ads.serve_page missing")

    monkeypatch.setattr(serving, "fetch_candidates", boom)
    r = get(client)
    assert r.status_code == 200
    assert r.json()["slots"] == [{"slot": s, "kind": "house"} for s in SLOTS]
    assert "max-age=60" not in r.headers["cache-control"]


def test_database_down_still_gives_placeholders():
    def factory():
        raise psycopg.OperationalError("down")
        yield  # pragma: no cover

    c = TestClient(create_app(conn_factory=factory))
    r = c.get(f"/api/v1/pages/{PAGE}/ads")
    assert r.status_code == 200 and len(r.json()["slots"]) == 5


def test_unexpected_exception_also_gives_placeholders(adb, client, monkeypatch):
    monkeypatch.setattr(serving, "fetch_candidates", lambda *a, **k: 1 / 0)
    assert get(client).status_code == 200


def test_page_path_is_normalised_and_bounded(client):
    assert get(client, "/Gujarat/Ahmedabad/Bopal/").status_code == 200
    assert client.get("/api/v1/pages/" + "a/" * 200 + "ads").status_code == 200  # placeholders


def test_text_only_ad_is_served_like_an_image_ad(adb, client):
    live_ad(adb, advertiser(adb), slot="strip", headline="Text only", body="No image here")
    live_ad(
        adb,
        advertiser(adb, name="Two"),
        slot="band",
        image_url="/ad-assets/" + "ab12" * 16 + ".webp",
    )
    s = by_slot(get(client))
    assert s["strip"]["kind"] == "sponsored" and s["strip"]["creative_format"] == "text"
    assert s["strip"]["image_url"] is None and s["strip"]["headline"] == "Text only"
    assert s["band"]["creative_format"] == "image_text" and s["band"]["image_url"]


def test_a_served_project_card_carries_the_rera_number_and_the_qr(adb, client):
    from tests.test_ads_model import QR

    live_ad(adb, advertiser(adb))
    card = by_slot(get(client))["strip"]
    assert card["rera_project_no"] == "PR/GJ/1" and card["rera_qr_asset"] == QR
