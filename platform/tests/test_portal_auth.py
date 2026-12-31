# ruff: noqa: F811, F401
"""Advertiser portal login, sessions, CSRF and rate limits (Plan 3 Task 5)."""

import re

import psycopg
import pyotp
import pytest

from tests.portal_support import (
    DATA_KEY,
    PASSWORD,
    csrf_of,
    invite,
    make_ad,
    make_advertiser,
    make_client,
    portal_dsn,
    sign_in,
    signed_in,
    su,
    wipe,
)


def test_good_login_sets_a_hardened_cookie_and_shows_the_dashboard(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    c = make_client()
    r = sign_in(c, adv)
    assert r.status_code == 303 and r.headers["location"] == "/advertiser/"
    cookie = r.headers["set-cookie"].lower()
    for flag in ("httponly", "secure", "samesite=strict", "path=/advertiser", "max-age=28800"):
        assert flag in cookie
    page = c.get("/advertiser/")
    assert page.status_code == 200 and "Acme Brokers" in page.text
    assert page.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_wrong_password_is_401_and_says_nothing_specific(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    c = make_client()
    r = sign_in(c, adv, password="wrong password here")
    assert r.status_code == 401
    ghost = sign_in(c, {**adv, "email": "ghost@example.com"})
    assert ghost.status_code == 401 and ghost.text == r.text  # same answer, same words


def test_five_failures_lock_the_account_even_from_a_new_ip(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    for _ in range(5):
        assert sign_in(make_client("10.2.0.1"), adv, password="bad password 123").status_code == 401
    assert sign_in(make_client("10.2.0.99"), adv).status_code == 429  # right password, still locked


def test_the_lockout_answer_is_the_branded_login_page_with_a_message_and_a_way_back(
    su, make_client
):
    adv = make_advertiser(su, "Acme Brokers")
    for _ in range(5):
        sign_in(make_client("10.2.1.1"), adv, password="bad password 123")
    r = sign_in(make_client("10.2.1.99"), adv)  # a new IP, the right password: still locked
    assert r.status_code == 429 and r.headers["retry-after"] == "900"
    assert r.headers["content-type"].startswith("text/html")
    assert (
        "Try again in 15 minutes" in r.text and "Advertiser sign in" in r.text
    )  # the real page, not JSON
    assert (
        'action="/advertiser/login"' in r.text and 'name="csrf_token"' in r.text
    )  # the form is there to retry
    assert "too_many_attempts" not in r.text
    cookie = r.headers["set-cookie"].lower()
    assert (
        "path=/advertiser" in cookie and "httponly" in cookie
    )  # the CSRF cookie is prepared for the retry
    token = r.text.split('name="csrf_token" value="')[1].split('"')[0]
    assert token and token in r.headers["set-cookie"]


def test_five_failures_lock_the_ip_across_emails(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    c = make_client("10.3.0.1")
    for n in range(5):
        assert sign_in(c, {**adv, "email": f"ghost{n}@example.com"}).status_code == 401
    assert sign_in(c, adv).status_code == 429
    assert sign_in(make_client("10.3.0.2"), adv).status_code == 303


def test_totp_is_required_when_enabled_and_a_code_is_single_use(su, make_client):
    adv = make_advertiser(su, "Secure Brokers", totp=True)
    c = make_client()
    assert sign_in(c, adv).status_code == 401  # password alone is not enough
    code = pyotp.TOTP(adv["secret"]).now()
    assert sign_in(make_client("10.4.0.2"), adv, code=code).status_code == 303
    assert sign_in(make_client("10.4.0.3"), adv, code=code).status_code == 401  # replay


def test_a_suspended_advertiser_cannot_sign_in(su, make_client):
    adv = make_advertiser(su, "Gone Brokers")
    su.execute("UPDATE ads.advertiser SET status='suspended' WHERE id=%s", (adv["id"],))
    assert sign_in(make_client(), adv).status_code == 401


def test_pages_redirect_to_login_when_signed_out(make_client):
    c = make_client()
    for path in (
        "/advertiser/",
        "/advertiser/creatives",
        "/advertiser/leads",
        "/advertiser/funnel",
    ):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/advertiser/login"
    assert c.post("/advertiser/logout").status_code in (401, 403)


def test_every_post_needs_a_csrf_token(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    c, _token = signed_in(make_client, adv)
    posts = [
        r
        for r in c.app.routes
        if "POST" in getattr(r, "methods", ()) and r.path.startswith("/advertiser")
    ]
    assert len(posts) >= 6
    for route in posts:
        path = route.path.replace("{lead_id}", "1").replace("{ad_id}", "1")
        r = c.post(path, data={"x": "y"})
        assert r.status_code == 403, path
        wrong = c.post(path, data={"csrf_token": "nope"}, headers={"X-CSRF-Token": "nope"})
        assert wrong.status_code == 403, path
    # and a signed-out visitor posting to the pre-login forms is refused too
    fresh = make_client("10.5.0.1")
    assert (
        fresh.post(
            "/advertiser/login", data={"email": adv["email"], "password": PASSWORD}
        ).status_code
        == 403
    )
    assert (
        fresh.post("/advertiser/setup", data={"token": "x", "password": PASSWORD}).status_code
        == 403
    )


def test_logout_deletes_the_session(su, make_client):
    adv = make_advertiser(su, "Acme Brokers")
    c, token = signed_in(make_client, adv)
    assert c.post("/advertiser/logout", data={"csrf_token": token}).status_code in (200, 303)
    assert c.get("/advertiser/", follow_redirects=False).status_code == 303
    assert su.execute("SELECT count(*) FROM portal.session").fetchone()[0] == 0


def test_invite_sets_a_password_once_and_then_the_user_can_sign_in(su, make_client):
    adv = make_advertiser(su, "New Builders")
    token = invite(su, adv)
    assert sign_in(make_client("10.6.0.1"), adv).status_code == 401  # no password yet
    c = make_client("10.6.0.2")
    page = c.get(f"/advertiser/setup?token={token}")
    assert page.status_code == 200 and adv["email"] in page.text
    ok = c.post(
        "/advertiser/setup",
        data={"token": token, "password": "a brand new password", "csrf_token": csrf_of(page.text)},
    )
    assert ok.status_code == 200
    again = c.get(f"/advertiser/setup?token={token}")
    assert again.status_code == 404  # single use
    assert sign_in(make_client("10.6.0.3"), adv, password="a brand new password").status_code == 303


def test_invite_can_enable_totp_and_the_code_then_works(su, make_client):
    adv = make_advertiser(su, "New Builders")
    token = invite(su, adv)
    c = make_client("10.6.1.1")
    page = c.get(f"/advertiser/setup?token={token}")
    ok = c.post(
        "/advertiser/setup",
        data={"token": token, "password": "a brand new password", "enable_totp": "yes",
              "csrf_token": csrf_of(page.text)},
    )  # fmt: skip
    secret = re.search(r"secret=([A-Z2-7]{32})", ok.text)
    assert ok.status_code == 200 and secret, "the authenticator key is shown once"
    assert "otpauth://totp/" in ok.text
    assert sign_in(make_client("10.6.1.2"), adv, password="a brand new password").status_code == 401
    code = pyotp.TOTP(secret.group(1)).now()
    assert (
        sign_in(
            make_client("10.6.1.3"), adv, password="a brand new password", code=code
        ).status_code
        == 303
    )


def test_a_short_invite_password_is_refused(su, make_client):
    adv = make_advertiser(su, "New Builders")
    token = invite(su, adv)
    c = make_client()
    page = c.get(f"/advertiser/setup?token={token}")
    r = c.post(
        "/advertiser/setup",
        data={"token": token, "password": "short", "csrf_token": csrf_of(page.text)},
    )
    assert r.status_code == 400


def test_the_portal_login_role_cannot_read_tables_directly(portal_dsn, su):
    """DB-enforced tenancy: the service role holds EXECUTE on portal functions and nothing else."""
    make_advertiser(su, "A Brokers")
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        for table in ("ads.ad", "ads.advertiser", "ads.placement", "ads.ad_event",
                      "ads.advertiser_user", "portal.session", "portal.lead_crm"):  # fmt: skip
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT 1 FROM {table} LIMIT 1")
        for internal in (
            "portal._who('x')",
            "portal._key()",
            "portal._totp_step('\\x00'::bytea, '1')",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT * FROM {internal}")


# -- credential proof lives in the database (Codex: no function may mint a session unproven) -------


def authenticate(conn, adv, password=PASSWORD, code="", ip="10.9.0.1"):
    conn.execute("SELECT set_config('atlas.portal_key', %s, false)", (DATA_KEY,))
    return conn.execute(
        "SELECT status, token, csrf FROM portal.authenticate(%s,%s,%s,%s)",
        (adv["email"], password, code, ip),
    ).fetchone()


def test_there_is_no_way_to_mint_a_session_without_the_credentials(portal_dsn, su):
    adv = make_advertiser(su, "Victim Brokers")
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        # the old two-step path (look a user up, then create a session for that id) is gone
        for call in ("portal.login_user(%s)", "portal.session_create(1, 'x'::bytea, 'c', 'ip', 8)",
                     "portal.claim_totp_step(1, 1)", "portal.login_failures('ip', 'e')"):  # fmt: skip
            with pytest.raises(
                (psycopg.errors.UndefinedFunction, psycopg.errors.InsufficientPrivilege)
            ):
                conn.execute(f"SELECT * FROM {call}", (adv["email"],) if "%s" in call else None)
        # the only door: authenticate. A wrong password creates nothing.
        status, token, csrf = authenticate(conn, adv, password="not the password!!")
        assert (status, token, csrf) == ("invalid", None, None)
    assert su.execute("SELECT count(*) FROM portal.session").fetchone()[0] == 0


def test_authenticate_returns_a_working_token_and_data_calls_need_that_exact_token(portal_dsn, su):
    a, b = make_advertiser(su, "Alpha Brokers"), make_advertiser(su, "Bravo Brokers")
    ad_b = make_ad(su, b)
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        status, token, csrf = authenticate(conn, a)
        assert status == "ok" and len(token) >= 40 and csrf
        assert (
            conn.execute(
                "SELECT advertiser_name FROM portal.session_info(%s)", (token,)
            ).fetchone()[0]
            == "Alpha Brokers"
        )
        # a token of tenant A reaches nothing of tenant B; guesses and altered tokens reach nothing
        assert conn.execute("SELECT portal.ad_get(%s, %s)", (token, ad_b)).fetchone()[0] is None
        for guess in (
            token[:-1] + ("A" if token[-1] != "A" else "B"),
            token.upper(),
            "",
            b.get("email", ""),
        ):
            assert (
                conn.execute("SELECT count(*) FROM portal.session_info(%s)", (guess,)).fetchone()[0]
                == 0
            )
    row = su.execute(
        "SELECT token_hash = digest(%s,'sha256') FROM portal.session", (token,)
    ).fetchone()
    assert row == (True,)  # only the hash of the token is stored


def test_database_totp_accepts_the_right_code_once_and_nothing_else(portal_dsn, su):
    adv = make_advertiser(su, "Secure Brokers", totp=True)
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        assert authenticate(conn, adv)[0] == "invalid"  # no code
        assert authenticate(conn, adv, code="000000")[0] == "invalid"
        assert authenticate(conn, adv, code="12345")[0] == "invalid"  # malformed
        assert su.execute("SELECT count(*) FROM portal.session").fetchone()[0] == 0
        code = pyotp.TOTP(adv["secret"]).now()
        assert authenticate(conn, adv, code=code, ip="10.9.1.1")[0] == "ok"
        assert (
            authenticate(conn, adv, code=code, ip="10.9.1.2")[0] == "invalid"
        )  # step already spent


def test_database_lockout_after_five_failures_even_with_the_right_password(portal_dsn, su):
    adv = make_advertiser(su, "Locked Brokers")
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        for n in range(5):
            assert (
                authenticate(conn, adv, password="wrong password!!", ip=f"10.9.2.{n}")[0]
                == "invalid"
            )
        assert authenticate(conn, adv, ip="10.9.2.99")[0] == "locked"
    assert su.execute("SELECT count(*) FROM portal.session").fetchone()[0] == 0


def test_a_stored_password_is_a_bcrypt_hash_never_the_password(su):
    adv = make_advertiser(su, "Hash Brokers")
    pw = su.execute(
        "SELECT pw_hash FROM ads.advertiser_user WHERE id=%s", (adv["user_id"],)
    ).fetchone()[0]
    assert pw.startswith("$2") and PASSWORD not in pw
