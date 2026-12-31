"""Plan 3 Task 7c: POST /api/v1/t, the first-party collector.

Rules under test: the raw IP is never stored; without consent there is no persistent id; DNT/GPC
means aggregate counting only and no linkage; bots are kept but flagged; searches are redacted;
oversize payloads are refused; a consenting, signed-in visitor feeds the accounts interest profile.
"""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from atlas_platform.accounts import geoip
from atlas_platform.accounts.consent import NOTICE_VERSION
from atlas_platform.analytics import api as t_api
from atlas_platform.analytics import collector
from atlas_platform.api.app import create_app
from tests.test_accounts import BASE, COOKIE, _env, account_id, signed_in  # noqa: F401
from tests.test_analytics_pure import CHROME_ANDROID, CHROME_WIN

IP = "8.8.8.8"
UA_BOT = "Googlebot/2.1 (+http://www.google.com/bot.html)"
VID = "v" * 8 + "ABCDEFGH12345678"
AREA = "gujarat/ahmedabad/bopal"


class FakeGeo:
    def get(self, ip):
        if ip != IP:
            return None
        return {
            "city": {"names": {"en": "Ahmedabad"}},
            "subdivisions": [{"names": {"en": "Gujarat"}}],
            "country": {"iso_code": "IN"},
        }


@pytest.fixture(autouse=True)
def _geo():
    geoip.set_reader(FakeGeo())
    yield
    geoip.set_reader(None)


@pytest.fixture(autouse=True)
def _fresh_limiter():
    t_api.limiter.reset()
    yield
    t_api.limiter.reset()


@pytest.fixture
def client(pg):
    pg.execute("DELETE FROM accounts.login_attempt")
    pg.execute("DELETE FROM analytics.event")

    def factory():
        pg.execute("SET LOCAL ROLE atlas_public")  # prove the grants: this is the real API role
        try:
            yield pg
        finally:
            pg.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory), base_url=BASE, client=(IP, 50000))


def send(client, events=None, ua=CHROME_WIN, headers=None, **envelope):
    body = {"v": 1, "events": events or [{"type": "page_view", "path": "/" + AREA}]} | envelope
    h = {"User-Agent": ua, "Content-Type": "text/plain;charset=UTF-8"} | (headers or {})
    return client.post("/api/v1/t", content=json.dumps(body), headers=h)


def rows(pg, cols="*", where="true"):
    cur = pg.execute(f"SELECT {cols} FROM analytics.event WHERE {where} ORDER BY id")
    names = [d.name for d in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]


# ---- the happy path and the response -----------------------------------------------------------


def test_a_batch_is_stored_with_server_enrichment(client, pg):
    r = send(
        client,
        [
            {"type": "page_view", "path": "/gujarat/ahmedabad/bopal?x=1", "area": AREA},
            {"type": "engaged_time", "path": "/gujarat/ahmedabad/bopal", "ms": 15000},
        ],
        ua=CHROME_ANDROID,
        ref="https://www.google.com/search?q=x",
        utm={"source": "Google", "medium": "cpc", "campaign": "bopal-flats"},
    )
    assert r.status_code == 204 and r.headers["cache-control"] == "no-store"
    got = rows(pg)
    assert [g["event_type"] for g in got] == ["page_view", "engaged_time"]
    first = got[0]
    assert first["page_path"] == "/gujarat/ahmedabad/bopal" and first["area_path"] == AREA
    assert (first["device"], first["browser"], first["os"]) == ("mobile", "Chrome", "Android")
    assert (first["city"], first["state"]) == ("Ahmedabad", "Gujarat")
    assert first["referrer_domain"] == "google.com"
    assert (first["utm_source"], first["utm_medium"], first["utm_campaign"]) == (
        "google", "cpc", "bopal-flats",
    )  # fmt: skip
    assert first["is_bot"] is False and got[1]["metric"] == 15000


def test_the_raw_ip_is_never_persisted(client, pg):
    send(client, headers={"X-Forwarded-For": IP})
    cols = [c[0] for c in pg.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='analytics'"
    ).fetchall()]  # fmt: skip
    assert not [c for c in cols if c in ("ip", "ip_addr", "remote_addr", "client_ip")]
    dump = json.dumps(
        [str(r) for r in pg.execute("SELECT e::text FROM analytics.event e").fetchall()]
        + [str(r) for r in pg.execute("SELECT s::text FROM analytics.daily_salt s").fetchall()]
    )
    assert IP not in dump and "8.8.8" not in dump


def test_public_role_has_no_table_access(pg):
    pg.execute("SET LOCAL ROLE atlas_public")
    try:
        with pytest.raises(Exception, match="permission denied"):
            pg.execute("SELECT count(*) FROM analytics.event")
    finally:
        pg.rollback()


# ---- identity ----------------------------------------------------------------------------------


def test_anonymous_id_is_stable_in_a_day_and_changes_the_next_day(client, pg, monkeypatch):
    base = datetime.now(UTC)
    for day in (0, 0, 1):
        monkeypatch.setattr(collector, "now_utc", lambda d=day: base + timedelta(days=d))
        assert send(client).status_code == 204
    a, b, c = (r["anon_id"] for r in rows(pg))
    assert a == b and a != c
    assert pg.execute("SELECT count(DISTINCT salt) FROM analytics.daily_salt").fetchone()[0] >= 2


def test_without_consent_no_persistent_id_is_stored(client, pg):
    for consent in ("denied", "unset"):
        send(client, consent=consent, vid=VID)
    send(client, vid=VID)  # no consent field at all
    got = rows(pg)
    assert len(got) == 3
    assert all(r["visitor_hash"] is None and r["consent"] == "none" for r in got)
    assert all(r["anon_id"] for r in got)  # the cookieless daily id still counts the visit


def test_consent_stores_a_hash_of_the_cookie_value_not_the_value(client, pg):
    send(client, consent="granted", vid=VID)
    row = rows(pg)[0]
    assert row["consent"] == "granted"
    assert bytes(row["visitor_hash"]) == hashlib.sha256(("vid|" + VID).encode()).digest()
    assert VID not in json.dumps(
        [str(r) for r in pg.execute("SELECT e::text FROM analytics.event e").fetchall()]
    )


def test_a_malformed_visitor_id_is_not_stored_even_with_consent(client, pg):
    send(client, consent="granted", vid="short")
    assert rows(pg)[0]["visitor_hash"] is None


DNT_HEADERS = [{"DNT": "1"}, {"Sec-GPC": "1"}]


def dnt_total(pg):
    return pg.execute("SELECT coalesce(sum(events), 0) FROM analytics.dnt_hour").fetchone()[0]


@pytest.mark.parametrize("header", DNT_HEADERS)
def test_dnt_and_gpc_leave_no_event_row_only_a_count(client, pg, header):
    pg.execute("DELETE FROM analytics.dnt_hour")
    signed_in(client, pg)
    consent_ad_interest(client)
    for _ in range(3):
        send(client, consent="granted", vid=VID, headers=header, ref="https://google.com/", events=[
            {"type": "locality_select", "path": "/x", "area": AREA},
            {"type": "search", "path": "/s", "q": "call 98765 43210 bopal", "n": 0}])  # fmt: skip
    assert rows(pg) == []  # ZERO rows in analytics.event
    assert dnt_total(pg) == 6  # N events raised the aggregate by N
    assert pg.execute("SELECT count(*) FROM accounts.interest").fetchone()[0] == 0
    assert pg.execute("SELECT count(*) FROM analytics.daily_salt").fetchone()[0] >= 0


@pytest.mark.parametrize("header", DNT_HEADERS)
def test_dnt_tier_stores_no_search_text_referrer_or_user_agent_anywhere(client, pg, header):
    pg.execute("DELETE FROM analytics.dnt_hour")
    send(client, headers=header, ref="https://secret-referrer.example/", events=[
        {"type": "search", "path": "/s", "q": "villa near sunrise tower", "n": 3}])  # fmt: skip
    cols = [r[0] for r in pg.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name='dnt_hour'")]  # fmt: skip
    assert set(cols) == {"hour", "page_path", "event_type", "device", "city", "events"}
    dump = " ".join(str(r) for r in pg.execute("SELECT d::text FROM analytics.dnt_hour d"))
    for needle in ("villa", "sunrise", "secret-referrer", "Mozilla", "Chrome", IP):
        assert needle not in dump
    assert "search" in dump  # counted as an event, with no text


@pytest.mark.parametrize("header", DNT_HEADERS)
def test_dnt_counts_are_hourly_and_keyed_on_page_type_device_city(client, pg, header):
    pg.execute("DELETE FROM analytics.dnt_hour")
    send(client, headers=header, ua=CHROME_ANDROID)
    send(client, headers=header, ua=CHROME_ANDROID)
    send(client, headers=header, ua=CHROME_WIN)
    got = pg.execute(
        "SELECT page_path, event_type, device, city, events, extract(minute FROM hour) "
        "FROM analytics.dnt_hour ORDER BY device"
    ).fetchall()
    assert got == [("/gujarat/ahmedabad/bopal", "page_view", "desktop", "Ahmedabad", 1, 0),
                   ("/gujarat/ahmedabad/bopal", "page_view", "mobile", "Ahmedabad", 2, 0)]  # fmt: skip


def test_a_bot_with_dnt_is_not_counted(client, pg):
    pg.execute("DELETE FROM analytics.dnt_hour")
    send(client, ua=UA_BOT, headers={"DNT": "1"})
    assert dnt_total(pg) == 0


# ---- account linking and the interest profile ---------------------------------------------------


def consent_ad_interest(client):
    r = client.put("/api/v1/me/consent/ad_interest", json={"notice_version": NOTICE_VERSION})
    assert r.status_code == 200, r.text


def test_signed_in_with_ad_interest_is_linked_and_feeds_the_profile(client, pg):
    signed_in(client, pg)
    consent_ad_interest(client)
    aid = account_id(pg)
    send(client, events=[
        {"type": "locality_select", "path": "/x", "area": AREA},
        {"type": "budget_lens_use", "path": "/x", "props": {"ptype": "flat", "budget": "50-75"}},
    ])  # fmt: skip
    assert {r["account_id"] for r in rows(pg)} == {aid}
    scores = {(k, key) for k, key, _ in pg.execute(
        "SELECT * FROM accounts.interest_scores(%s)", (aid,)).fetchall()}  # fmt: skip
    assert {("area", AREA), ("ptype", "flat"), ("budget", "50-75")} <= scores


def test_signed_in_without_ad_interest_is_not_linked(client, pg):
    signed_in(client, pg)
    send(client, events=[{"type": "locality_select", "path": "/x", "area": AREA}])
    assert rows(pg)[0]["account_id"] is None
    assert pg.execute("SELECT count(*) FROM accounts.interest").fetchone()[0] == 0


def test_withdrawing_ad_interest_stops_linking_on_the_next_request(client, pg):
    signed_in(client, pg)
    consent_ad_interest(client)
    send(client)
    assert client.delete("/api/v1/me/consent/ad_interest").status_code == 200
    send(client)
    assert [r["account_id"] is not None for r in rows(pg)] == [True, False]


def test_a_session_cookie_is_not_rotated_by_analytics(client, pg):
    signed_in(client, pg)
    before = client.cookies.get(COOKIE)
    send(client)
    assert client.cookies.get(COOKIE) == before  # only /me endpoints rotate


# ---- bots, validation, limits -------------------------------------------------------------------


def test_bots_are_stored_flagged(client, pg):
    send(client, ua=UA_BOT)
    assert rows(pg)[0]["is_bot"] is True


def test_search_is_redacted_before_storage(client, pg):
    send(client, events=[
        {"type": "search", "path": "/search", "q": "call 98765 43210 near 12 Shanti Nagar", "n": 0}])  # fmt: skip
    row = rows(pg)[0]
    assert row["search_query"] == "call [phone] near [address]" and row["results"] == 0
    assert "98765" not in json.dumps(
        [str(r) for r in pg.execute("SELECT e::text FROM analytics.event e").fetchall()]
    )


def test_a_search_must_say_how_many_results_it_had_and_zero_is_valid(client, pg):
    """docs/platform/ANALYTICS_COLLECTOR.md: a zero-result search sends n:0. A missing n is a malformed event, never an
    unclassified search stored with results=NULL."""
    missing = send(client, events=[{"type": "search", "path": "/s", "q": "bopal villa"}])
    assert missing.status_code == 400
    assert rows(pg) == []
    zero = send(client, events=[{"type": "search", "path": "/s", "q": "bopal villa", "n": 0}])
    assert zero.status_code == 204
    row = rows(pg)[0]
    assert row["results"] == 0 and row["search_query"] == "bopal villa"
    one = send(client, events=[{"type": "search", "path": "/s", "q": "bopal", "n": 3}])
    assert one.status_code == 204 and rows(pg)[-1]["results"] == 3


def test_an_oversize_event_is_rejected_whole_batch(client, pg):
    big = {"type": "search", "path": "/s", "q": "a" * 5000, "n": 1}
    r = send(client, [{"type": "page_view", "path": "/ok"}, big])
    assert r.status_code == 413 and r.headers["cache-control"] == "no-store"
    assert rows(pg) == []  # nothing from the batch was kept


def test_more_than_twelve_events_is_a_413(client, pg):
    r = send(client, [{"type": "page_view", "path": "/p"}] * 13)
    assert r.status_code == 413 and rows(pg) == []
    assert send(client, [{"type": "page_view", "path": "/p"}] * 12).status_code == 204


def _padded(size: int) -> bytes:
    """A valid batch padded with trailing whitespace to exactly `size` bytes."""
    body = json.dumps({"v": 1, "events": [{"type": "page_view", "path": "/p"}]}).encode()
    return body + b" " * (size - len(body))


def test_the_body_limit_fits_under_the_proxy_cap(client, pg):
    from atlas_platform.analytics.model import MAX_BODY_BYTES

    assert MAX_BODY_BYTES == 56 * 1024 < 64 * 1024  # Caddy caps /api/* at 64 KiB
    ok = client.post(
        "/api/v1/t", content=_padded(MAX_BODY_BYTES), headers={"User-Agent": CHROME_WIN}
    )
    assert ok.status_code == 204
    over = client.post(
        "/api/v1/t", content=_padded(MAX_BODY_BYTES + 1), headers={"User-Agent": CHROME_WIN}
    )
    assert over.status_code == 413 and over.json() == {"error": "payload_too_large"}


def test_an_oversize_body_is_rejected_before_parsing(client, pg):
    r = client.post("/api/v1/t", content=b"x" * 200_000, headers={"User-Agent": CHROME_WIN})
    assert r.status_code == 413


@pytest.mark.parametrize(
    "event",
    [
        {"type": "wat", "path": "/p"},
        {"type": "page_view"},  # no path
        {"type": "page_view", "path": "https://evil.example/x"},
        {"type": "page_view", "path": "/p", "area": "not a slug"},
        {"type": "scroll_depth", "path": "/p", "pct": 33},
        {"type": "web_vital", "path": "/p", "name": "FID", "value": 1},
        {"type": "engaged_time", "path": "/p", "ms": -5},
        {"type": "page_view", "path": "/p", "props": {"ptype": "x" * 200}},
    ],
)
def test_invalid_events_are_a_400_and_store_nothing(client, pg, event):
    r = send(client, [event])
    assert r.status_code == 400 and r.headers["cache-control"] == "no-store"
    assert rows(pg) == []


def test_garbage_json_is_a_400(client):
    r = client.post("/api/v1/t", content="{not json", headers={"User-Agent": CHROME_WIN})
    assert r.status_code == 400


def test_the_collector_is_rate_limited_per_client(client, monkeypatch):
    monkeypatch.setattr(t_api.limiter, "limit", 3)
    assert [send(client).status_code for _ in range(5)] == [204, 204, 204, 429, 429]
    r = send(client)
    assert r.headers["retry-after"] and r.headers["cache-control"] == "no-store"


def test_outbound_click_keeps_only_the_domain(client, pg):
    send(client, events=[{"type": "outbound_click", "path": "/p", "props": {
        "target": "https://www.rera.gujarat.gov.in/path?token=abc"}}])  # fmt: skip
    assert rows(pg)[0]["props"] == {"target": "rera.gujarat.gov.in"}


def test_forget_deletes_a_consented_visitors_events(client, pg):
    send(client, consent="granted", vid=VID)
    send(client)
    r = client.post("/api/v1/t/forget", content=json.dumps({"vid": VID}))
    assert r.status_code == 204
    assert [r["visitor_hash"] for r in rows(pg)] == [None]


def test_a_late_beacon_after_forget_cannot_recreate_rows_under_the_withdrawn_id(client, pg):
    send(client, consent="granted", vid=VID)  # an earlier batch, stored
    delayed = {
        "consent": "granted",
        "vid": VID,
    }  # a sendBeacon batch still in flight when the visitor withdrew
    assert (
        client.post("/api/v1/t/forget", content=json.dumps({"vid": VID})).status_code == 204
    )  # forget arrives FIRST
    assert rows(pg, "visitor_hash") == []
    assert (
        send(client, **delayed).status_code == 204
    )  # the late batch arrives: accepted quietly, stored nowhere
    assert rows(pg, where="visitor_hash is not null or consent = 'granted'") == []
    other = "w" * 8 + "ABCDEFGH12345678"
    send(client, consent="granted", vid=other)  # a different visitor is unaffected
    assert len(rows(pg, where="consent = 'granted'")) == 1


def test_forget_tombstones_are_hashes_only_and_expire(client, pg):
    client.post("/api/v1/t/forget", content=json.dumps({"vid": VID}))
    assert pg.execute(
        "SELECT count(*), bool_and(octet_length(visitor_hash) = 32) FROM analytics.forgotten_visitor"
    ).fetchone() == (1, True)
    assert pg.execute("SELECT analytics.purge_forgotten()").fetchone()[0] == 0  # fresh: kept
    pg.execute("UPDATE analytics.forgotten_visitor SET forgotten_at = now() - interval '31 days'")
    assert pg.execute("SELECT analytics.purge_forgotten()").fetchone()[0] == 1
    send(
        client, consent="granted", vid=VID
    )  # after expiry the id could only be new in practice; the table no longer blocks it
    assert len(rows(pg, where="consent = 'granted'")) == 1


def test_consentless_events_share_the_daily_id_and_the_next_day_differs(client, pg, monkeypatch):
    base = datetime.now(UTC)
    for day in (0, 0, 1):
        monkeypatch.setattr(collector, "now_utc", lambda d=day: base + timedelta(days=d))
        send(client)
    a, b, c = (r["anon_id"] for r in rows(pg))
    assert a is not None and a == b and c is not None and c != a


def test_deeply_nested_json_is_a_400_not_a_500(client):
    r = client.post("/api/v1/t", content=b"[" * 50_000, headers={"User-Agent": CHROME_WIN})
    assert r.status_code == 400


def test_control_characters_in_a_search_do_not_break_storage(client, pg):
    r = send(client, [{"type": "search", "path": "/s", "q": "bopal\x00 flats\x07", "n": 1}])
    assert r.status_code == 204 and rows(pg)[0]["search_query"] == "bopal flats"


def test_the_default_budget_is_thirty_batches_a_minute():
    assert t_api.limiter.limit == 30


def test_a_js_error_may_carry_the_pre_hydration_mutation_names_and_nothing_free_form(client, pg):
    """ERR-017: a React #418 beacon names which tag.attribute pairs changed before hydration (names only: no text, no values)."""
    ok = send(client, [{"type": "js_error", "path": "/" + AREA, "props": {"err": "Minified React error 418", "mut": "html.data-theme div.data-ready"}}])
    assert ok.status_code in (200, 202, 204), ok.text
    assert rows(pg, "props", "event_type='js_error'")[-1]["props"]["mut"] == "html.data-theme div.data-ready"
    bad = send(client, [{"type": "js_error", "path": "/" + AREA, "props": {"err": "x", "mut": "<img src=x onerror=1>"}}])
    assert bad.status_code >= 400  # characters outside letters, digits and . : _ - space are refused
