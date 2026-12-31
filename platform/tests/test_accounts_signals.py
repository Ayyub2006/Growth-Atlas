# ruff: noqa: F811
"""Plan 3 Task 7b: consented phone (OTP via a stub transport), coarse and precise location,
decaying interest profile, consent ledger, audience signal, erasure, "Your data".

The rule under test: nothing personal is stored or used without its own, separate, recorded consent,
and withdrawal takes effect on the next request.
"""

import json
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform.accounts import alerts, audience, geoip, outbox
from atlas_platform.accounts.consent import NOTICE_VERSION
from atlas_platform.accounts.transport import FileTransport
from tests.test_accounts import (  # noqa: F401
    ALICE,
    BASE,
    COOKIE,
    KEY,
    _env,
    account_id,
    areas,
    client,
    link_from,
    login,
    newest_body,
    post_verify,
    signed_in,
)

PHONE = "+91 98765 43210"
PHONE_E164 = "+919876543210"
GEO_IP = "8.8.8.8"  # a public address; the fake database below maps it to Ahmedabad


class FakeGeo:
    def get(self, ip):
        if ip != GEO_IP:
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


def consent(client, purpose, version=NOTICE_VERSION):
    return client.put(f"/api/v1/me/consent/{purpose}", json={"notice_version": version})


def withdraw(client, purpose):
    return client.delete(f"/api/v1/me/consent/{purpose}")


def count(pg, table, where="true"):
    return pg.execute(f"SELECT count(*) FROM accounts.{table} WHERE {where}").fetchone()[0]


def otp_code(pg) -> str:
    return re.search(r"\b(\d{6})\b", newest_body(pg, "phone_otp")).group(1)


def verified_phone(client, pg):
    """The account's own, required phone: verified by OTP with NO consent given."""
    assert client.post("/api/v1/me/phone", json={"phone": PHONE}).status_code == 202
    assert client.post("/api/v1/me/phone/verify", json={"code": otp_code(pg)}).status_code == 200


# ---- no bundling, ledger -------------------------------------------------------------------


def test_logging_in_grants_no_consent(client, pg):
    signed_in(client, pg)
    assert count(pg, "consent_event") == 0
    data = client.get("/api/v1/me/data").json()
    assert data["consents"] == {
        "phone_alerts": False,
        "ad_interest": False,
        "precise_location": False,
    }


def test_the_consent_ledger_is_versioned_timestamped_and_idempotent(client, pg):
    signed_in(client, pg)
    assert consent(client, "ad_interest").status_code == 200
    assert consent(client, "ad_interest").status_code == 200  # already granted: no second row
    assert withdraw(client, "ad_interest").status_code == 200
    assert withdraw(client, "ad_interest").status_code == 200
    rows = pg.execute(
        "SELECT purpose, action, notice_version, at IS NOT NULL FROM accounts.consent_event "
        "ORDER BY id"
    ).fetchall()
    assert rows == [
        ("ad_interest", "grant", NOTICE_VERSION, True),
        ("ad_interest", "withdraw", NOTICE_VERSION, True),
    ]
    history = client.get("/api/v1/me/data").json()["consent_history"]
    assert [h["action"] for h in history] == ["grant", "withdraw"]
    with pytest.raises(psycopg.errors.RaiseException):  # append-only
        pg.execute("UPDATE accounts.consent_event SET action = 'grant'")


def test_a_consent_needs_the_current_notice_version_and_a_known_purpose(client, pg):
    signed_in(client, pg)
    assert consent(client, "ad_interest", "old-notice").status_code == 409
    assert consent(client, "everything").status_code == 404
    assert client.put("/api/v1/me/consent/ad_interest", json={}).status_code == 422
    assert count(pg, "consent_event") == 0


# ---- phone ---------------------------------------------------------------------------------


def test_the_phone_is_account_data_and_needs_no_consent(client, pg):
    signed_in(client, pg)
    assert client.get("/api/v1/me").json()["needs_phone"] is True
    assert client.post("/api/v1/me/phone", json={"phone": PHONE}).status_code == 202
    assert count(pg, "account", "phone_enc IS NOT NULL") == 1 and count(pg, "consent_event") == 0
    assert client.get("/api/v1/me").json()["needs_phone"] is True  # not verified yet
    assert client.post("/api/v1/me/phone/verify", json={"code": otp_code(pg)}).status_code == 200
    assert client.get("/api/v1/me").json()["needs_phone"] is False
    data = client.get("/api/v1/me/data").json()
    assert data["profile_complete"] is True and data["consents"]["phone_alerts"] is False


def test_a_verified_phone_with_alerts_off_works_and_no_marketing_is_sent(client, pg, tmp_path):
    signed_in(client, pg)
    verified_phone(client, pg)
    aid = account_id(pg)
    assert alerts.enqueue_sms_marketing(pg, aid, "New projects in Bopal") is False
    assert count(pg, "outbox", "kind = 'sms_marketing'") == 0
    outbox.deliver_pending(pg, FileTransport(tmp_path / "out"))  # only the OTP goes out
    assert [f.name for f in (tmp_path / "out").iterdir() if "sms-" in f.name]
    assert not any("Bopal" in f.read_text() for f in (tmp_path / "out").iterdir())
    consent(client, "phone_alerts")  # opting in to marketing is what enables it
    assert alerts.enqueue_sms_marketing(pg, aid, "New projects in Bopal") is True
    assert count(pg, "outbox", "kind = 'sms_marketing'") == 1


def test_marketing_needs_a_verified_phone_even_with_consent(client, pg):
    signed_in(client, pg)
    consent(client, "phone_alerts")
    client.post("/api/v1/me/phone", json={"phone": PHONE})  # stored, not verified
    assert alerts.enqueue_sms_marketing(pg, account_id(pg), "hello") is False
    assert count(pg, "outbox", "kind = 'sms_marketing'") == 0


def test_withdrawing_alerts_keeps_the_phone_and_drops_queued_marketing(client, pg):
    signed_in(client, pg)
    verified_phone(client, pg)
    consent(client, "phone_alerts")
    aid = account_id(pg)
    assert alerts.enqueue_sms_marketing(pg, aid, "hello") is True
    assert withdraw(client, "phone_alerts").status_code == 200
    assert count(pg, "account", "phone_enc IS NOT NULL AND phone_verified_at IS NOT NULL") == 1
    assert count(pg, "outbox", "kind = 'sms_marketing'") == 0  # queued marketing is withdrawn too
    assert alerts.enqueue_sms_marketing(pg, aid, "hello") is False
    data = client.get("/api/v1/me/data").json()
    assert data["phone"]["verified"] is True and data["profile_complete"] is True


def test_delivery_rechecks_consent_for_a_marketing_message_already_queued(client, pg, tmp_path):
    signed_in(client, pg)
    verified_phone(client, pg)
    consent(client, "phone_alerts")
    assert alerts.enqueue_sms_marketing(pg, account_id(pg), "hello") is True
    pg.execute(  # a withdrawal that left the row behind (e.g. a racing writer)
        "INSERT INTO accounts.consent_event(account_id, purpose, action, notice_version) "
        "VALUES (%s, 'phone_alerts', 'withdraw', 'x')",
        (account_id(pg),),
    )
    outbox.deliver_pending(pg, FileTransport(tmp_path / "out"))
    assert not any("hello" in f.read_text() for f in (tmp_path / "out").iterdir())


def test_the_required_phone_cannot_be_deleted_only_replaced(client, pg):
    signed_in(client, pg)
    verified_phone(client, pg)
    assert client.delete("/api/v1/me/phone").status_code == 409
    assert count(pg, "account", "phone_enc IS NOT NULL") == 1
    aid = account_id(pg)
    pg.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        pg.execute("SELECT accounts.phone_remove(%s)", (aid,))


def test_phone_is_encrypted_and_verified_by_otp_through_a_stub_transport(client, pg, tmp_path):
    signed_in(client, pg)
    assert client.post("/api/v1/me/phone", json={"phone": PHONE}).status_code == 202
    enc, h, verified = pg.execute(
        "SELECT phone_enc, phone_hash, phone_verified_at FROM accounts.account"
    ).fetchone()
    assert verified is None and b"98765" not in bytes(enc) and PHONE_E164.encode() not in bytes(enc)
    assert pg.execute("SELECT pgp_sym_decrypt(%s, %s)", (enc, KEY)).fetchone()[0] == PHONE_E164
    assert bytes(h) == pg.execute("SELECT hmac(%s, %s, 'sha256')", (PHONE_E164, KEY)).fetchone()[0]
    code = otp_code(pg)
    stored = pg.execute("SELECT code_hash FROM accounts.phone_otp").fetchone()[0]
    assert code.encode() not in bytes(stored)  # the code is kept only as a keyed hash
    out = tmp_path / "sms"
    outbox.deliver_pending(pg, FileTransport(out))
    sms = [f for f in out.iterdir() if PHONE_E164 in f.read_text()]
    assert len(sms) == 1 and code in sms[0].read_text()  # the stub transport "sent" it
    assert client.post("/api/v1/me/phone/verify", json={"code": code}).status_code == 200
    assert count(pg, "account", "phone_verified_at IS NOT NULL") == 1
    assert (
        client.post("/api/v1/me/phone/verify", json={"code": code}).status_code == 400
    )  # single use


def test_otp_locks_after_five_wrong_codes_and_expires(client, pg):
    signed_in(client, pg)
    client.post("/api/v1/me/phone", json={"phone": PHONE})
    code = otp_code(pg)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/api/v1/me/phone/verify", json={"code": wrong}).status_code == 400
    assert client.post("/api/v1/me/phone/verify", json={"code": code}).status_code == 400  # locked
    assert count(pg, "account", "phone_verified_at IS NOT NULL") == 0
    pg.execute("DELETE FROM accounts.phone_otp")
    pg.execute("DELETE FROM accounts.outbox WHERE channel='sms'")
    assert client.post("/api/v1/me/phone", json={"phone": PHONE}).status_code == 202
    code = otp_code(pg)
    pg.execute("UPDATE accounts.phone_otp SET expires_at = now() - interval '1 second'")
    assert client.post("/api/v1/me/phone/verify", json={"code": code}).status_code == 400


def test_otp_requests_are_limited_and_a_bad_number_is_rejected(client, pg):
    signed_in(client, pg)
    assert client.post("/api/v1/me/phone", json={"phone": "12345"}).status_code == 400
    assert client.post("/api/v1/me/phone", json={"phone": "not a number"}).status_code == 400
    codes = [client.post("/api/v1/me/phone", json={"phone": PHONE}).status_code for _ in range(5)]
    assert codes == [202, 202, 202, 429, 429]
    assert count(pg, "phone_otp") == 3


# ---- location ------------------------------------------------------------------------------


def test_login_stores_coarse_city_and_state_and_the_raw_ip_only_encrypted_for_30_days(pg, client):
    c = TestClient(client.app, base_url=BASE, client=(GEO_IP, 50000))
    assert c.post("/api/v1/me/login", json={"email": ALICE}).status_code == 202
    assert post_verify(c, link_from(newest_body(pg, "login"), "verify")).status_code == 303
    row = pg.execute("SELECT city, state, country FROM accounts.location").fetchone()
    assert row == ("Ahmedabad", "Gujarat", "IN")
    (ip_enc,) = pg.execute("SELECT ip_enc FROM accounts.login_ip").fetchone()
    assert GEO_IP.encode() not in bytes(ip_enc)
    assert pg.execute("SELECT pgp_sym_decrypt(%s, %s)", (ip_enc, KEY)).fetchone()[0] == GEO_IP
    shown = json.dumps(c.get("/api/v1/me/data").json())
    assert GEO_IP not in shown and "Ahmedabad" in shown
    pg.execute("UPDATE accounts.login_ip SET at = now() - interval '31 days'")
    pg.execute("SELECT accounts.purge_stale()")
    assert count(pg, "login_ip") == 0
    assert (
        count(pg, "location", "city = 'Ahmedabad'") == 1
    )  # the coarse place stays; the IP does not


def test_login_works_without_a_geoip_database_or_a_public_ip(client, pg):
    geoip.set_reader(None)
    signed_in(client, pg)  # test client address is not an IP at all
    assert count(pg, "location") == 0 and count(pg, "login_ip") == 0


def test_no_precise_location_is_stored_without_consent(client, pg):
    signed_in(client, pg)
    r = client.post("/api/v1/me/location/precise", json={"lat": 23.0225, "lon": 72.5714})
    assert r.status_code == 403 and r.json()["error"] == "consent_required"
    assert count(pg, "location", "precise_lat IS NOT NULL") == 0
    aid = account_id(pg)
    with pytest.raises(psycopg.errors.RaiseException, match="consent_required"):
        pg.execute(
            "INSERT INTO accounts.location(account_id, precise_lat, precise_lon) "
            "VALUES (%s, 23.02, 72.57)",
            (aid,),
        )


def test_precise_location_is_rounded_to_about_a_kilometre_and_clearable(client, pg):
    signed_in(client, pg)
    consent(client, "precise_location")
    r = client.post("/api/v1/me/location/precise", json={"lat": 23.02251, "lon": 72.57149})
    assert r.status_code == 200 and r.json() == {"lat": 23.02, "lon": 72.57}
    lat, lon = pg.execute("SELECT precise_lat, precise_lon FROM accounts.location").fetchone()
    assert (float(lat), float(lon)) == (23.02, 72.57)  # the raw reading is never stored
    assert client.get("/api/v1/me/data").json()["location"]["precise"] == {
        "lat": 23.02,
        "lon": 72.57,
    }
    assert client.delete("/api/v1/me/location/precise").status_code == 200
    assert count(pg, "location", "precise_lat IS NOT NULL") == 0


def test_precise_location_rejects_nonsense_and_withdrawal_deletes_it(client, pg):
    signed_in(client, pg)
    consent(client, "precise_location")
    for bad in ({"lat": 91, "lon": 0}, {"lat": 0, "lon": 181}, {"lat": "x", "lon": 1}, {}):
        assert client.post("/api/v1/me/location/precise", json=bad).status_code in (400, 422)
    client.post("/api/v1/me/location/precise", json={"lat": 23.02, "lon": 72.57})
    assert withdraw(client, "precise_location").status_code == 200
    assert count(pg, "location", "precise_lat IS NOT NULL") == 0


# ---- interest profile ----------------------------------------------------------------------


def bump(client, kind="area", key="gujarat/ahmedabad/bopal"):
    return client.post("/api/v1/me/interest", json={"kind": kind, "key": key})


def test_no_interest_is_recorded_without_consent_b(client, pg, areas):
    signed_in(client, pg)
    r = bump(client)
    assert r.status_code == 200 and r.json() == {"recorded": False}
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")  # saving an area is not consent either
    assert count(pg, "interest") == 0
    with pytest.raises(psycopg.errors.RaiseException, match="consent_required"):
        pg.execute(
            "INSERT INTO accounts.interest(account_id, kind, key, score) VALUES (%s,'area','x',1)",
            (account_id(pg),),
        )


def test_interest_decays_with_a_90_day_half_life_and_can_be_reset(client, pg, areas):
    signed_in(client, pg)
    consent(client, "ad_interest")
    assert bump(client).json() == {"recorded": True}
    assert bump(client, "ptype", "flat").status_code == 200
    first = {
        (i["kind"], i["key"]): i["score"] for i in client.get("/api/v1/me/data").json()["interests"]
    }
    assert first[("area", "gujarat/ahmedabad/bopal")] == pytest.approx(1.0, abs=0.01)
    pg.execute("UPDATE accounts.interest SET updated_at = now() - interval '90 days'")
    later = {
        (i["kind"], i["key"]): i["score"] for i in client.get("/api/v1/me/data").json()["interests"]
    }
    assert later[("area", "gujarat/ahmedabad/bopal")] == pytest.approx(0.5, abs=0.01)
    assert bump(client).status_code == 200  # a new view adds to the decayed score
    now = {
        (i["kind"], i["key"]): i["score"] for i in client.get("/api/v1/me/data").json()["interests"]
    }
    assert now[("area", "gujarat/ahmedabad/bopal")] == pytest.approx(1.5, abs=0.01)
    assert client.delete("/api/v1/me/interest").status_code == 200
    assert count(pg, "interest") == 0 and client.get("/api/v1/me/data").json()["interests"] == []


def test_interest_input_is_validated(client, pg):
    signed_in(client, pg)
    consent(client, "ad_interest")
    for bad in (
        {"kind": "email", "key": "x"},
        {"kind": "area", "key": "Not A Path!"},
        {"kind": "ptype", "key": "castle"},
        {"kind": "budget", "key": "lots"},
        {"kind": "area", "key": "a/b/c" + "d" * 200},
    ):
        assert client.post("/api/v1/me/interest", json=bad).status_code == 400, bad
    assert bump(client, "budget", "50-75").status_code == 200  # a lakh band, never an exact amount
    assert count(pg, "interest") == 1


def test_saving_an_area_adds_interest_only_when_consented(client, pg, areas):
    signed_in(client, pg)
    consent(client, "ad_interest")
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    assert count(pg, "interest", "kind = 'area' AND key = 'gujarat/ahmedabad/bopal'") == 1


def test_withdrawing_consent_b_deletes_the_profile(client, pg, areas):
    signed_in(client, pg)
    consent(client, "ad_interest")
    bump(client)
    assert withdraw(client, "ad_interest").status_code == 200
    assert count(pg, "interest") == 0
    assert bump(client).json() == {"recorded": False}


# ---- audience signal -----------------------------------------------------------------------


def session_cookie(client) -> str:
    return client.cookies.get(COOKIE)


def test_audience_is_none_without_consent_b(client, pg, areas):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    bump(client)
    assert audience.audience_for(pg, session_cookie(client)) is None


def test_audience_carries_areas_types_and_coarse_city_but_never_an_identity(pg, client, areas):
    c = TestClient(client.app, base_url=BASE, client=(GEO_IP, 50000))
    c.post("/api/v1/me/login", json={"email": ALICE})
    post_verify(c, link_from(newest_body(pg, "login"), "verify"))
    consent(c, "ad_interest")
    c.post("/api/v1/me/saved/gujarat/ahmedabad/satellite")
    bump(c, "area", "gujarat/ahmedabad/bopal")
    bump(c, "ptype", "flat")
    got = audience.audience_for(pg, session_cookie(c))
    assert got == {
        "areas": ["gujarat/ahmedabad/satellite", "gujarat/ahmedabad/bopal"],  # by score, then path
        "ptypes": ["flat"],
        "city": "Ahmedabad",
        "state": "Gujarat",
    }
    shown = json.dumps(got)
    assert ALICE not in shown and "email" not in shown and "account" not in shown


def test_withdrawal_takes_effect_on_the_next_request(client, pg, areas):
    signed_in(client, pg)
    consent(client, "ad_interest")
    bump(client)
    cookie = session_cookie(client)
    assert audience.audience_for(pg, cookie) is not None
    withdraw(client, "ad_interest")
    assert audience.audience_for(pg, cookie) is None


def test_audience_needs_a_live_session(client, pg, areas):
    signed_in(client, pg)
    consent(client, "ad_interest")
    cookie = session_cookie(client)
    assert audience.audience_for(pg, None) is None
    assert audience.audience_for(pg, "not-a-session") is None
    assert audience.audience_for(pg, "x" * 500) is None
    pg.execute("UPDATE accounts.session SET expires_at = now() - interval '1 second'")
    assert audience.audience_for(pg, cookie) is None


def test_audience_lookup_does_not_rotate_or_extend_the_session(client, pg):
    signed_in(client, pg)
    consent(client, "ad_interest")
    before = count(pg, "session")
    audience.audience_for(pg, session_cookie(client))
    assert count(pg, "session") == before


def test_the_audience_function_is_callable_by_the_public_role(client, pg):
    signed_in(client, pg)
    consent(client, "ad_interest")
    pg.execute("SET LOCAL ROLE atlas_public")
    try:
        assert audience.audience_for(pg, session_cookie(client)) is not None
    finally:
        pg.execute("RESET ROLE")


# ---- your data, erasure --------------------------------------------------------------------


def test_your_data_shows_what_is_held_without_the_email_or_the_full_phone(pg, client, areas):
    c = TestClient(client.app, base_url=BASE, client=(GEO_IP, 50000))
    c.post("/api/v1/me/login", json={"email": ALICE})
    post_verify(c, link_from(newest_body(pg, "login"), "verify"))
    verified_phone(c, pg)
    consent(c, "ad_interest")
    bump(c)
    d = c.get("/api/v1/me/data").json()
    assert d["phone"] == {"masked": "******3210", "verified": True}
    assert d["location"]["city"] == "Ahmedabad" and d["notice_version"] == NOTICE_VERSION
    assert [i["key"] for i in d["interests"]] == ["gujarat/ahmedabad/bopal"]
    shown = json.dumps(d)
    assert ALICE not in shown and "98765" not in shown and GEO_IP not in shown


def test_erasure_deletes_phone_location_profile_and_consents_and_leaves_a_receipt(
    pg, client, areas
):
    c = TestClient(client.app, base_url=BASE, client=(GEO_IP, 50000))
    c.post("/api/v1/me/login", json={"email": ALICE})
    post_verify(c, link_from(newest_body(pg, "login"), "verify"))
    verified_phone(c, pg)
    consent(c, "ad_interest")
    consent(c, "precise_location")
    c.post("/api/v1/me/location/precise", json={"lat": 23.02, "lon": 72.57})
    c.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    aid = account_id(pg)
    assert c.delete("/api/v1/me").status_code == 200
    for table in ("account", "location", "login_ip", "phone_otp", "interest", "consent_event"):
        assert count(pg, table) == 0, table
    assert count(pg, "outbox", "channel = 'sms'") == 0
    receipt = pg.execute(
        "SELECT account_id, had_phone, had_location, had_profile, consent_events "
        "FROM accounts.erasure_receipt"
    ).fetchall()
    assert receipt == [(aid, True, True, True, 2)]
    assert PHONE_E164 not in repr(receipt) and ALICE not in repr(receipt)


# ---- headers -------------------------------------------------------------------------------


def test_every_new_endpoint_is_no_store(client, pg):
    seen = [
        client.get("/api/v1/me/data"),  # 401
        client.put("/api/v1/me/consent/ad_interest", json={"notice_version": NOTICE_VERSION}),
        client.post("/api/v1/me/phone", json={"phone": PHONE}),
        client.post("/api/v1/me/location/precise", json={"lat": 1, "lon": 1}),
        client.post("/api/v1/me/interest", json={"kind": "ptype", "key": "flat"}),
    ]
    signed_in(client, pg)
    seen += [
        client.get("/api/v1/me/data"),
        consent(client, "ad_interest", "stale"),  # 409
        consent(client, "ad_interest"),
        client.post("/api/v1/me/phone", json={"phone": PHONE}),  # 403
        client.post("/api/v1/me/phone/verify", json={"code": "123456"}),
        client.post("/api/v1/me/phone/verify", json={}),  # 422
        client.delete("/api/v1/me/phone"),
        client.post("/api/v1/me/location/precise", json={"lat": 1, "lon": 1}),  # 403
        client.delete("/api/v1/me/location/precise"),
        client.post("/api/v1/me/interest", json={"kind": "ptype", "key": "flat"}),
        client.delete("/api/v1/me/interest"),
        withdraw(client, "ad_interest"),
    ]
    for r in seen:
        assert r.headers.get("cache-control") == "no-store", (r.request.url, r.status_code)


def test_the_new_account_tables_are_closed_to_the_public_role(client, pg):
    signed_in(client, pg)
    for table in ("consent_event", "location", "login_ip", "phone_otp", "interest"):
        pg.execute("SAVEPOINT s")
        pg.execute("SET LOCAL ROLE atlas_public")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            pg.execute(f"SELECT * FROM accounts.{table}")
        pg.execute("ROLLBACK TO SAVEPOINT s")


def test_the_real_dbip_database_resolves_a_public_address(monkeypatch):
    """Runs where the DB-IP Lite file and the maxminddb package exist (the server image)."""
    import os

    pytest.importorskip("maxminddb")
    path = os.environ.get("ATLAS_GEOIP_DB")
    if not path or not os.path.exists(path):
        pytest.skip("ATLAS_GEOIP_DB is not set to a DB-IP Lite file")
    geoip.set_reader(geoip._UNSET)
    place = geoip.lookup("103.21.58.10")
    assert place is not None and place.country == "IN" and place.city
    assert geoip.lookup("10.0.0.1") is None  # private ranges are never looked up


def test_advertiser_reporting_has_no_visitor_identifier_column():
    from atlas_platform.ads import reporting

    banned = ("account", "email", "phone", "session", "visitor", "ip", "user", "lat", "lon")
    for col in reporting.COLUMNS:
        parts = re.split(r"[^a-z]+", col.lower())
        assert not any(b in parts for b in banned), col
