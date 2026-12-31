"""Plan 3 Task 7: visitor accounts (magic link, no passwords), saved areas, weekly teaser alerts.

The address is PII: encrypted + keyed hash at rest, never in a log, a public response or a receipt.
"""

import hashlib
import logging
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from atlas_platform import gujrera, series
from atlas_platform.accounts import alerts, links, outbox
from atlas_platform.accounts.transport import FileTransport, get_transport
from atlas_platform.api.app import create_app
from tests.test_gujrera import AS_OF, SEEDS, prow, write_rows

KEY = "test-key-0123456789"
BASE = "https://atlas.test"
ALICE = "alice@example.com"
COOKIE = "__Host-atlas_session"
PRICE = re.compile(r"₹|\d\s*/\s*sq\s*ft", re.IGNORECASE)


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_PII_KEY", KEY)
    monkeypatch.setenv("ATLAS_PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("ATLAS_MAIL_DEV_DIR", str(tmp_path / "mail"))


@pytest.fixture
def client(pg):
    pg.execute("DELETE FROM accounts.login_attempt")  # the limiter starts empty in every test

    def factory():
        pg.execute("SET LOCAL ROLE atlas_public")  # prove the grants: this is the real API role
        try:
            yield pg
        finally:
            pg.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory), base_url=BASE)


def newest_body(pg, kind) -> str:
    row = pg.execute(
        "SELECT pgp_sym_decrypt(body_enc, %s) FROM accounts.outbox WHERE kind=%s "
        "ORDER BY id DESC LIMIT 1",
        (KEY, kind),
    ).fetchone()
    return row[0]


def link_from(body: str, needle: str) -> str:
    m = re.search(rf"https://atlas\.test(/api/v1/me/{needle}\?\S+)", body)
    assert m, body
    return m.group(1)


def login(client, pg, email=ALICE):
    assert client.post("/api/v1/me/login", json={"email": email}).status_code == 202
    return link_from(newest_body(pg, "login"), "verify")


def token_of(url: str) -> str:
    return url.split("t=", 1)[1]


def post_verify(client, url_or_token: str, **kw):
    token = token_of(url_or_token) if "t=" in url_or_token else url_or_token
    return client.post("/api/v1/me/verify", data={"t": token}, follow_redirects=False, **kw)


def signed_in(client, pg, email=ALICE) -> TestClient:
    r = post_verify(client, login(client, pg, email))
    assert r.status_code == 303, r.text
    return client


def account_id(pg, email=ALICE) -> int:
    return pg.execute(
        "SELECT id FROM accounts.account WHERE email_hash = hmac(lower(%s), %s, 'sha256')",
        (email, KEY),
    ).fetchone()[0]


@pytest.fixture
def areas(pg):
    pg.execute("INSERT INTO area(level,name) VALUES ('country','India') ON CONFLICT DO NOTHING")
    st = pg.execute(
        "INSERT INTO area(level,name,parent_id) VALUES ('state','Gujarat',"
        "(SELECT id FROM area WHERE level='country' AND name='India')) RETURNING id"
    ).fetchone()[0]
    city = pg.execute(
        "INSERT INTO area(level,name,parent_id) VALUES ('city','Ahmedabad',%s) RETURNING id", (st,)
    ).fetchone()[0]
    ids = {}
    for name in ("Bopal", "Satellite", "Thaltej", "Gota"):
        ids[name] = pg.execute(
            "INSERT INTO area(level,name,parent_id) VALUES ('locality',%s,%s) RETURNING id",
            (name, city),
        ).fetchone()[0]
    return ids


# ---- login ---------------------------------------------------------------------------------


def test_login_answers_the_same_for_known_and_unknown_emails(client, pg):
    first = client.post("/api/v1/me/login", json={"email": ALICE})
    again = client.post("/api/v1/me/login", json={"email": ALICE})
    other = client.post("/api/v1/me/login", json={"email": "nobody@example.com"})
    junk = client.post("/api/v1/me/login", json={"email": "not-an-email"})
    assert {r.status_code for r in (first, again, other, junk)} == {202}
    assert first.json() == again.json() == other.json() == junk.json()


def test_token_is_stored_only_as_a_sha256_hash(client, pg):
    url = login(client, pg)
    raw = url.split("t=", 1)[1]
    digest = hashlib.sha256(raw.encode()).digest()
    rows = pg.execute("SELECT token_hash, expires_at - now() FROM accounts.token").fetchall()
    assert [bytes(r[0]) for r in rows] == [digest]
    assert 14 * 60 < rows[0][1].total_seconds() <= 15 * 60  # 15-minute expiry
    stored = pg.execute("SELECT count(*) FROM accounts.token WHERE token_hash=%s", (raw.encode(),))
    assert stored.fetchone()[0] == 0


def test_verify_sets_a_hardened_session_cookie(client, pg):
    r = post_verify(client, login(client, pg))
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    low = cookie.lower()
    assert "httponly" in low and "secure" in low and "samesite=lax" in low
    assert "max-age=2592000" in low and "path=/" in low and "domain" not in low


def test_a_get_shows_a_sign_in_page_and_leaves_the_token_usable(client, pg):
    url = login(client, pg)
    page = client.get(url, follow_redirects=False)
    assert page.status_code == 200 and "Sign in to Realty Atlas" in page.text
    assert 'method="post"' in page.text and f'value="{token_of(url)}"' in page.text
    assert COOKIE not in page.headers.get("set-cookie", "")
    used = pg.execute("SELECT used_at FROM accounts.token").fetchone()[0]
    assert used is None


def test_a_scanner_get_then_the_visitors_post_signs_in(client, pg):
    url = login(client, pg)
    TestClient(client.app, base_url=BASE).get(url)  # a mail scanner prefetches the link
    TestClient(client.app, base_url=BASE).get(url)
    r = post_verify(client, url)
    assert r.status_code == 303 and COOKIE in r.headers["set-cookie"]


def test_the_post_consumes_the_token_once_and_a_replay_fails(client, pg):
    url = login(client, pg)
    assert post_verify(client, url).status_code == 303
    again = post_verify(TestClient(client.app, base_url=BASE), url)
    assert again.status_code == 400 and COOKIE not in again.headers.get("set-cookie", "")


def test_expired_token_is_rejected(client, pg):
    url = login(client, pg)
    pg.execute("UPDATE accounts.token SET expires_at = now() - interval '1 second'")
    assert post_verify(client, url).status_code == 400


def test_unknown_malformed_and_foreign_origin_posts_are_rejected(client, pg):
    url = login(client, pg)
    assert post_verify(client, "nope").status_code == 400
    assert post_verify(client, "bad token!").status_code == 400
    assert client.post("/api/v1/me/verify", follow_redirects=False).status_code == 400
    assert client.get("/api/v1/me/verify", follow_redirects=False).status_code == 400
    foreign = post_verify(client, url, headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 400
    assert post_verify(client, url, headers={"Origin": BASE}).status_code == 303  # still usable


def test_session_rotates_on_use_and_the_old_one_dies_after_a_short_grace(client, pg):
    signed_in(client, pg)
    old = client.cookies.get(COOKIE)
    assert client.get("/api/v1/me").status_code == 200
    new = client.cookies.get(COOKIE)
    assert new and new != old
    pg.execute(
        "UPDATE accounts.session SET expires_at = now() - interval '1 second' "
        "WHERE token_hash = %s",
        (hashlib.sha256(old.encode()).digest(),),
    )
    stale = TestClient(client.app, base_url=BASE)
    stale.cookies.set(COOKIE, old)
    assert stale.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/me").status_code == 200  # the rotated one still works


def test_login_is_limited_to_five_an_hour_per_email_without_telling_anyone(client, pg):
    codes = [client.post("/api/v1/me/login", json={"email": ALICE}).status_code for _ in range(7)]
    assert codes == [202] * 7
    assert pg.execute("SELECT count(*) FROM accounts.token").fetchone()[0] == 5
    assert pg.execute("SELECT count(*) FROM accounts.outbox").fetchone()[0] == 5


def test_login_is_limited_to_twenty_an_hour_per_ip(client, pg):
    codes = [
        client.post("/api/v1/me/login", json={"email": f"u{i}@example.com"}).status_code
        for i in range(22)
    ]
    assert codes[:20] == [202] * 20 and codes[20:] == [429, 429]
    assert pg.execute("SELECT count(*) FROM accounts.token").fetchone()[0] == 20


# ---- saved areas ---------------------------------------------------------------------------


def test_a_fourth_saved_area_is_a_409(client, pg, areas):
    signed_in(client, pg)
    for slug in ("bopal", "satellite", "thaltej"):
        assert client.post(f"/api/v1/me/saved/gujarat/ahmedabad/{slug}").status_code == 200
    assert client.post("/api/v1/me/saved/gujarat/ahmedabad/gota").status_code == 409
    assert client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal").status_code == 200  # idempotent
    saved = client.get("/api/v1/me").json()["saved"]
    assert saved == [
        "gujarat/ahmedabad/bopal",
        "gujarat/ahmedabad/satellite",
        "gujarat/ahmedabad/thaltej",
    ]
    assert client.delete("/api/v1/me/saved/gujarat/ahmedabad/bopal").status_code == 200
    assert client.post("/api/v1/me/saved/gujarat/ahmedabad/gota").status_code == 200


def test_saved_area_needs_a_login_and_a_real_area(client, pg, areas):
    assert client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal").status_code == 401
    signed_in(client, pg)
    assert client.post("/api/v1/me/saved/gujarat/ahmedabad/atlantis").status_code == 404


def test_the_database_itself_refuses_a_fourth_saved_area(pg, areas):
    aid = pg.execute(
        "INSERT INTO accounts.account(email_enc,email_hash) VALUES ('\\x00','\\x01') RETURNING id"
    ).fetchone()[0]
    for loc in ("Bopal", "Satellite", "Thaltej"):
        pg.execute(
            "INSERT INTO accounts.saved_area(account_id, area_id) VALUES (%s,%s)", (aid, areas[loc])
        )
    with pytest.raises(Exception, match="saved_area_limit"):
        pg.execute(
            "INSERT INTO accounts.saved_area(account_id, area_id) VALUES (%s,%s)",
            (aid, areas["Gota"]),
        )


# ---- alerts --------------------------------------------------------------------------------


def seed_changes(pg, areas, tmp_path):
    """Bopal's page changed and two projects registered there; prices must not leak."""
    series.load_sources(pg, SEEDS / "sources.yaml")
    rows = [prow(1, project_name="Rate ₹5,000/sqft Heights"), prow(2, project_name="Lake View")]
    gujrera.import_gujrera(pg, write_rows(tmp_path, rows), AS_OF)
    for (eid,) in pg.execute("SELECT id FROM entity WHERE source_id='gujrera'").fetchall():
        pg.execute("UPDATE entity SET first_seen = current_date WHERE id=%s", (eid,))
        pg.execute(
            "INSERT INTO project_locality(entity_id, area_id) VALUES (%s,%s)",
            (eid, areas["Bopal"]),
        )
    pg.execute(
        "INSERT INTO page_state(path, content_hash, data_updated) "
        "VALUES ('/gujarat/ahmedabad/bopal','h1',%s)",
        (date(2026, 11, 20),),
    )


def enable_alerts(client, pg):
    assert client.post("/api/v1/me/alerts").status_code == 202
    confirm = link_from(newest_body(pg, "alerts_confirm"), "alerts/confirm")
    assert client.get(confirm).status_code == 200


def test_alerts_need_double_opt_in(client, pg, areas, tmp_path):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    seed_changes(pg, areas, tmp_path)
    aid = account_id(pg)
    assert client.post("/api/v1/me/alerts").status_code == 202
    assert client.get("/api/v1/me").json()["alerts"] == "pending"
    assert alerts.build_weekly(pg, aid) == []  # not confirmed: nothing is ever built
    confirm = link_from(newest_body(pg, "alerts_confirm"), "alerts/confirm")
    assert client.get(confirm).status_code == 200
    assert client.get("/api/v1/me").json()["alerts"] == "on"
    assert client.get(confirm).status_code == 400  # single use
    assert len(alerts.build_weekly(pg, aid)) == 1


def test_weekly_teaser_has_headlines_links_and_no_price_numbers(client, pg, areas, tmp_path):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    seed_changes(pg, areas, tmp_path)
    enable_alerts(client, pg)
    (mail,) = alerts.build_weekly(pg, account_id(pg))
    text = mail.subject + "\n" + mail.body
    assert not PRICE.search(text), text
    assert f"{BASE}/gujarat/ahmedabad/bopal" in mail.body  # a link to the page
    assert "Bopal" in mail.body and "Lake View" in mail.body
    assert "Rate" not in mail.body  # a title that quotes a price is not used
    assert "/api/v1/me/unsubscribe?" in mail.body


def test_no_changes_means_no_email(client, pg, areas, tmp_path):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    enable_alerts(client, pg)
    assert alerts.build_weekly(pg, account_id(pg)) == []
    seed_changes(pg, areas, tmp_path)
    assert len(alerts.build_weekly(pg, account_id(pg))) == 1
    assert alerts.enqueue_weekly(pg) == 1
    assert alerts.enqueue_weekly(pg) == 0  # already told them about this change


def alerts_state(pg, aid):
    return pg.execute("SELECT alerts_state FROM accounts.account WHERE id=%s", (aid,)).fetchone()[0]


def test_a_signed_get_only_shows_a_confirm_page_and_leaves_alerts_on(client, pg):
    signed_in(client, pg)
    enable_alerts(client, pg)
    aid = account_id(pg)
    url = links.unsubscribe_path(aid)
    page = TestClient(client.app, base_url=BASE).get(url)
    assert page.status_code == 200 and 'method="post"' in page.text and "<button" in page.text
    assert alerts_state(pg, aid) == "on"  # a scanner prefetching the link changes nothing


def test_a_signed_post_unsubscribes_without_a_login(client, pg):
    signed_in(client, pg)
    enable_alerts(client, pg)
    aid = account_id(pg)
    url = links.unsubscribe_path(aid)
    anon = TestClient(client.app, base_url=BASE)
    one_click = anon.post(url, data={"List-Unsubscribe": "One-Click"})  # RFC 8058 body
    assert one_click.status_code == 200 and alerts_state(pg, aid) == "off"
    assert anon.post(url).status_code == 200  # repeats are fine


def test_an_unsigned_or_tampered_unsubscribe_is_a_400_on_get_and_post(client, pg):
    signed_in(client, pg)
    enable_alerts(client, pg)
    aid = account_id(pg)
    sig = links.unsubscribe_path(aid)[-64:]
    bad = [
        f"/api/v1/me/unsubscribe?a={aid}&s={'0' * 64}",
        f"/api/v1/me/unsubscribe?a={aid + 1}&s={sig}",
        f"/api/v1/me/unsubscribe?a={aid}",
        "/api/v1/me/unsubscribe",
    ]
    for url in bad:
        assert client.get(url).status_code == 400, url
        assert client.post(url).status_code == 400, url
    assert alerts_state(pg, aid) == "on"


def test_the_weekly_email_carries_the_one_click_headers(client, pg, areas, tmp_path):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    seed_changes(pg, areas, tmp_path)
    enable_alerts(client, pg)
    aid = account_id(pg)
    (mail,) = alerts.build_weekly(pg, aid)
    url = links.unsubscribe_url(aid)
    assert mail.headers == {
        "List-Unsubscribe": f"<{url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    assert alerts.enqueue_weekly(pg) == 1
    stored = pg.execute("SELECT headers FROM accounts.outbox WHERE kind='weekly'").fetchone()[0]
    assert stored == mail.headers
    out = tmp_path / "out"
    outbox.deliver_pending(pg, FileTransport(out))
    sent = [
        f.read_text()
        for f in out.iterdir()
        if "weekly" in f.read_text() or "updates" in f.read_text()
    ]
    assert any(
        f"List-Unsubscribe: <{url}>" in t
        and "List-Unsubscribe-Post: List-Unsubscribe=One-Click" in t
        for t in sent
    )


# ---- PII -----------------------------------------------------------------------------------


def test_email_is_encrypted_at_rest_with_a_keyed_hash_for_lookup(client, pg):
    login(client, pg)
    enc, h = pg.execute("SELECT email_enc, email_hash FROM accounts.account").fetchone()
    assert ALICE.encode() not in bytes(enc) and b"example.com" not in bytes(enc)
    assert pg.execute("SELECT pgp_sym_decrypt(%s, %s)", (enc, KEY)).fetchone()[0] == ALICE
    assert bytes(h) == pg.execute("SELECT hmac(%s, %s, 'sha256')", (ALICE, KEY)).fetchone()[0]
    out = pg.execute("SELECT to_enc, body_enc FROM accounts.outbox").fetchone()
    assert all(ALICE.encode() not in bytes(c) for c in out)  # the queue is encrypted too
    attempts = pg.execute("SELECT key_hash FROM accounts.login_attempt").fetchall()
    assert attempts and all(ALICE.encode() not in bytes(a[0]) for a in attempts)


def test_the_public_role_cannot_read_account_tables(client, pg):
    login(client, pg)
    for table in ("account", "token", "session", "outbox", "saved_area", "login_attempt"):
        pg.execute("SAVEPOINT s")
        pg.execute("SET LOCAL ROLE atlas_public")
        with pytest.raises(Exception, match="permission denied"):
            pg.execute(f"SELECT * FROM accounts.{table}")
        pg.execute("ROLLBACK TO SAVEPOINT s")


def test_no_email_in_logs_or_public_responses(client, pg, caplog):
    caplog.set_level(logging.DEBUG)
    signed_in(client, pg)
    me = client.get("/api/v1/me")
    client.delete("/api/v1/me")
    assert ALICE not in caplog.text and "example.com" not in caplog.text
    assert ALICE not in me.text and ALICE not in str(me.headers)


def test_erasure_deletes_the_account_and_leaves_a_receipt_without_pii(client, pg, areas):
    signed_in(client, pg)
    client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal")
    enable_alerts(client, pg)
    aid = account_id(pg)
    r = client.delete("/api/v1/me")
    assert r.status_code == 200
    assert COOKIE in r.headers["set-cookie"] and "max-age=0" in r.headers["set-cookie"].lower()
    for table in ("account", "token", "session", "saved_area", "outbox"):
        assert pg.execute(f"SELECT count(*) FROM accounts.{table}").fetchone()[0] == 0, table
    receipt = pg.execute("SELECT * FROM accounts.erasure_receipt").fetchall()
    assert len(receipt) == 1 and receipt[0][1] == aid
    assert ALICE not in repr(receipt) and "example.com" not in repr(receipt)
    assert client.get("/api/v1/me").status_code == 401


# ---- headers -------------------------------------------------------------------------------


def test_every_me_and_login_response_is_no_store(client, pg, areas):
    seen = [
        client.post("/api/v1/me/login", json={"email": ALICE}),
        client.post("/api/v1/me/login", json={}),  # validation error
        client.post("/api/v1/me/login", content="not json"),
        client.get("/api/v1/me/verify?t=bad", follow_redirects=False),  # confirm page
        client.get("/api/v1/me/verify", follow_redirects=False),  # 400
        client.post("/api/v1/me/verify", data={"t": "bad"}),
        client.get("/api/v1/me"),  # 401
        client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal"),  # 401
        client.get("/api/v1/me/unsubscribe?a=1&s=x"),
        client.post("/api/v1/me/unsubscribe?a=1&s=x"),
        client.get("/api/v1/me/alerts/confirm?t=x"),
    ]
    signed_in(client, pg)
    seen += [
        client.get("/api/v1/me"),
        client.post("/api/v1/me/saved/gujarat/ahmedabad/bopal"),
        client.post("/api/v1/me/saved/gujarat/ahmedabad/atlantis"),  # 404
        client.post("/api/v1/me/alerts"),
        client.delete("/api/v1/me/saved/gujarat/ahmedabad/bopal"),
        client.delete("/api/v1/me"),
    ]
    assert len(seen) == 17
    for r in seen:
        assert r.headers.get("cache-control") == "no-store", (r.request.url, r.status_code)


def test_accounts_endpoints_degrade_when_the_key_is_missing(client, monkeypatch, caplog):
    monkeypatch.delenv("ATLAS_PII_KEY")
    r = client.post("/api/v1/me/login", json={"email": ALICE})
    assert r.status_code == 503 and r.json() == {"error": "accounts_unavailable"}
    assert r.headers["cache-control"] == "no-store"
    assert ALICE not in caplog.text


# ---- outbox + transport --------------------------------------------------------------------


def test_outbox_delivers_through_the_file_transport_and_blanks_the_body(client, pg, tmp_path):
    login(client, pg)
    assert outbox.deliver_pending(pg, FileTransport(tmp_path / "out")) == 1
    (f,) = list((tmp_path / "out").iterdir())
    assert oct(f.stat().st_mode & 0o777) == "0o600"
    assert ALICE in f.read_text() and "/api/v1/me/verify?t=" in f.read_text()
    sent_at, body = pg.execute("SELECT sent_at, body_enc FROM accounts.outbox").fetchone()
    assert sent_at is not None and body is None  # the link is not kept once it is sent
    assert outbox.deliver_pending(pg, FileTransport(tmp_path / "out")) == 0


def test_a_failing_transport_keeps_the_message_and_logs_no_address(client, pg, caplog):
    login(client, pg)

    class Boom:
        def send(self, mail):
            raise OSError(f"cannot reach {mail.to}")

    caplog.set_level(logging.DEBUG)
    assert outbox.deliver_pending(pg, Boom()) == 0
    assert ALICE not in caplog.text
    row = pg.execute("SELECT attempts, sent_at, last_error FROM accounts.outbox").fetchone()
    assert row == (1, None, "OSError")


def test_there_is_no_real_provider(monkeypatch):
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "smtp")
    with pytest.raises(ValueError, match="no such mail transport"):
        get_transport()
    monkeypatch.setenv("ATLAS_MAIL_TRANSPORT", "file")
    assert isinstance(get_transport(), FileTransport)
