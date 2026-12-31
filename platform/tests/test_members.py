"""Members: sign up, sign in, sessions, lockout, password change, the admin role and the authenticator step-up.

The address is PII (encrypted + keyed hash at rest, never in a log); a password is never stored, only an argon2id hash made by the API.
"""

import logging

import pyotp
import pytest
from fastapi.testclient import TestClient

from atlas_platform.api.app import create_app

KEY = "test-key-0123456789"
BASE = "https://atlas.test"
COOKIE = "__Host-ga_session"
EMAIL = "nash@example.com"
PW = "correct horse battery 7"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("ATLAS_PII_KEY", KEY)
    monkeypatch.setenv("ATLAS_PUBLIC_BASE_URL", BASE)
    monkeypatch.delenv("MEMBERS_REGISTRATION", raising=False)


@pytest.fixture
def client(pg):
    def factory():
        pg.execute(
            "SET LOCAL ROLE atlas_public"
        )  # the real API role: grants are proven, not assumed
        try:
            yield pg
        finally:
            pg.execute("RESET ROLE")

    return TestClient(create_app(conn_factory=factory), base_url=BASE)


def reg(client, email=EMAIL, pw=PW, name="Nash"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": pw, "name": name})


def login(client, email=EMAIL, pw=PW):
    return client.post("/api/v1/auth/login", json={"email": email, "password": pw})


def make_admin(pg, email=EMAIL):
    pg.execute("SELECT set_config('atlas.pii_key', %s, false)", (KEY,))
    assert pg.execute("SELECT members.cli_set_role(%s, 'admin')", (email,)).fetchone()[0] is True


def enrol(client):
    """Admin signs in, enrols an authenticator and passes the step-up; returns the TOTP secret."""
    secret = client.post("/api/v1/auth/admin/totp/begin").json()["secret"]
    r = client.post("/api/v1/auth/admin/totp/verify", json={"code": pyotp.TOTP(secret).now()})
    assert r.status_code == 200 and r.json()["user"]["mfa_fresh"] is True
    return secret


def test_register_signs_the_member_in_and_stores_no_address_or_password_in_clear(client, pg):
    r = reg(client)
    assert (
        r.status_code == 201
        and r.json()["user"]["email"] == EMAIL
        and r.json()["user"]["role"] == "member"
    )
    sc = r.headers["set-cookie"].lower()
    assert (
        COOKIE.lower() in sc
        and "httponly" in sc
        and "secure" in sc
        and "samesite=lax" in sc
        and "path=/" in sc
        and "domain" not in sc
    )
    assert r.headers["cache-control"] == "no-store"
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["user"]["name"] == "Nash"
    pg.execute("RESET ROLE")
    enc, pw = pg.execute("SELECT email_enc, pw_hash FROM members.member").fetchone()
    assert EMAIL.encode() not in bytes(enc) and pw.startswith("$argon2id$") and PW not in pw


def test_atlas_public_has_no_table_access(client, pg):
    reg(client)
    pg.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(Exception, match="permission denied"):
        pg.execute("SELECT * FROM members.member")


def test_duplicate_address_weak_password_and_bad_address_are_refused(client):
    assert reg(client).status_code == 201
    client.cookies.clear()
    assert reg(client).status_code == 409
    assert reg(client, email=EMAIL.upper()).status_code == 409  # addresses are case-insensitive
    assert reg(client, email="x@example.com", pw="short").status_code == 422
    assert reg(client, email="x@example.com", pw="password1234").status_code == 422
    assert (
        reg(client, email="nasher@example.com", pw="nasher-is-me-1").status_code == 422
    )  # contains the local part
    assert reg(client, email="not-an-address").status_code == 422


def test_login_logout_and_a_wrong_address_looks_like_a_wrong_password(client):
    reg(client)
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401
    bad_pw, bad_addr = (
        login(client, pw="wrong password here"),
        login(client, email="nobody@example.com"),
    )
    assert bad_pw.status_code == bad_addr.status_code == 401 and bad_pw.json() == bad_addr.json()
    ok = login(client)
    assert ok.status_code == 200 and client.get("/api/v1/auth/me").json()["user"]["email"] == EMAIL
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_five_wrong_passwords_lock_the_address_for_fifteen_minutes_and_a_good_login_clears_the_count(
    client,
):
    reg(client)
    client.post("/api/v1/auth/logout")
    for _ in range(4):
        assert login(client, pw="wrong password here").status_code == 401
    assert login(client).status_code == 200  # still allowed, and it clears the counter
    client.post("/api/v1/auth/logout")
    for _ in range(5):
        assert login(client, pw="wrong password here").status_code == 401
    locked = login(client)  # the right password too: locked
    assert locked.status_code == 429 and locked.headers["retry-after"] == "900"


def test_a_foreign_origin_cannot_post_and_a_closed_registration_refuses(client, monkeypatch):
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"email": EMAIL, "password": PW},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": EMAIL, "password": PW},
            headers={"Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    monkeypatch.setenv("MEMBERS_REGISTRATION", "closed")
    assert reg(client).status_code == 403


def test_the_address_and_password_never_reach_the_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    reg(client)
    login(client, pw="wrong password here")
    text = caplog.text
    assert EMAIL not in text and PW not in text and "wrong password here" not in text


def test_password_change_needs_the_current_password_and_ends_other_sessions(client):
    reg(client)
    other = TestClient(client.app, base_url=BASE)
    assert login(other).status_code == 200
    assert (
        client.post(
            "/api/v1/auth/password",
            json={"current": "not the password", "new": "a brand new passphrase 9"},
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/auth/password", json={"current": PW, "new": "short"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/password", json={"current": PW, "new": "a brand new passphrase 9"}
        ).status_code
        == 200
    )
    assert other.get("/api/v1/auth/me").status_code == 401  # the other session is gone
    assert client.get("/api/v1/auth/me").status_code == 200  # this one stays
    client.post("/api/v1/auth/logout")
    assert (
        login(client).status_code == 401
        and login(client, pw="a brand new passphrase 9").status_code == 200
    )


def test_a_member_is_not_an_admin_and_admin_routes_refuse_before_and_after_promotion_without_the_step_up(
    client, pg
):
    reg(client)
    for path in ("/api/v1/auth/admin/users", "/api/v1/auth/admin/audit"):
        assert client.get(path).status_code == 403  # a plain member
    assert client.post("/api/v1/auth/admin/totp/begin").status_code == 403
    make_admin(pg)
    client.post(
        "/api/v1/auth/logout"
    )  # promotion signed them out everywhere; sign in again as admin
    assert login(client).json()["user"]["role"] == "admin"
    r = client.get("/api/v1/auth/admin/users")
    assert (
        r.status_code == 403 and r.json()["error"] == "step_up_required"
    )  # an admin without a recent code
    enrol(client)
    assert client.get("/api/v1/auth/admin/users").status_code == 200


def test_a_wrong_authenticator_code_is_refused_and_five_wrong_codes_block_for_fifteen_minutes(
    client, pg
):
    reg(client)
    make_admin(pg)
    login(client)
    secret = client.post("/api/v1/auth/admin/totp/begin").json()["secret"]
    for _ in range(5):
        assert (
            client.post("/api/v1/auth/admin/totp/verify", json={"code": "000000"}).status_code
            == 401
        )
    blocked = client.post("/api/v1/auth/admin/totp/verify", json={"code": pyotp.TOTP(secret).now()})
    assert blocked.status_code == 429


def test_enrolment_can_not_be_restarted_once_a_code_was_confirmed(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)
    assert client.post("/api/v1/auth/admin/totp/begin").status_code == 409


def test_admin_promotes_another_member_but_never_changes_themself_or_demotes_the_last_admin(
    client, pg
):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)
    me = client.get("/api/v1/auth/me").json()["user"]["id"]
    second = TestClient(client.app, base_url=BASE)
    assert reg(second, email="two@example.com", name="Two").status_code == 201
    users = {u["email"]: u for u in client.get("/api/v1/auth/admin/users").json()["users"]}
    assert users[EMAIL]["role"] == "admin" and users["two@example.com"]["role"] == "member"
    assert (
        client.post(f"/api/v1/auth/admin/users/{me}/role", json={"role": "member"}).status_code
        == 409
    )  # not yourself; also the last admin
    assert (
        client.post(
            f"/api/v1/auth/admin/users/{me}/status", json={"status": "disabled"}
        ).status_code
        == 409
    )
    two = users["two@example.com"]["id"]
    assert (
        client.post(f"/api/v1/auth/admin/users/{two}/role", json={"role": "admin"}).status_code
        == 200
    )
    assert second.get("/api/v1/auth/me").status_code == 401  # a changed role signs them out
    assert (
        client.post(f"/api/v1/auth/admin/users/{two}/role", json={"role": "bogus"}).status_code
        == 422
    )
    actions = [e["action"] for e in client.get("/api/v1/auth/admin/audit").json()["events"]]
    assert "set_role" in actions and "register" in actions and "admin_step_up" in actions


def test_disabling_a_member_ends_their_sessions_and_blocks_sign_in(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)
    victim = TestClient(client.app, base_url=BASE)
    reg(victim, email="v@example.com")
    vid = next(
        u["id"]
        for u in client.get("/api/v1/auth/admin/users").json()["users"]
        if u["email"] == "v@example.com"
    )
    assert (
        client.post(
            f"/api/v1/auth/admin/users/{vid}/status", json={"status": "disabled"}
        ).status_code
        == 200
    )
    assert victim.get("/api/v1/auth/me").status_code == 401
    assert login(victim, email="v@example.com").status_code == 401
    assert (
        client.post(f"/api/v1/auth/admin/users/{vid}/status", json={"status": "active"}).status_code
        == 200
    )
    assert login(victim, email="v@example.com").status_code == 200


def test_the_database_itself_refuses_admin_functions_to_a_member_even_if_the_api_asked(client, pg):
    reg(client)
    h = __import__("hashlib").sha256(client.cookies.get(COOKIE).encode()).digest()
    with pytest.raises(Exception, match="not allowed"):
        pg.execute("SELECT * FROM members.admin_list(%s)", (h,))


def test_cli_set_role_is_not_callable_by_the_public_role(client, pg):
    reg(client)
    pg.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(Exception, match="permission denied"):
        pg.execute("SELECT members.cli_set_role(%s, 'admin')", (EMAIL,))


def test_the_database_computes_rfc_6238_codes(pg):
    """RFC 6238 appendix B, SHA-1, secret '12345678901234567890', T = 59 s -> step 1 -> 94287082 (8 digits), i.e. 287082 in 6."""
    key = bytes.fromhex("3132333435363738393031323334353637383930")
    assert pg.execute("SELECT members._totp(%s, 1)", (key,)).fetchone()[0] == "287082"
    assert (
        pg.execute("SELECT members._totp(%s, 37037036)", (key,)).fetchone()[0] == "081804"
    )  # T = 1111111109 s -> 07081804


def test_a_code_works_once_even_inside_its_window(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    secret = enrol(client)
    client.post("/api/v1/auth/logout")
    login(client)
    code = pyotp.TOTP(secret).now()
    first = client.post("/api/v1/auth/admin/totp/verify", json={"code": code})
    assert first.status_code in (200, 401)  # 401 only when this very step was the one used to enrol
    client.post("/api/v1/auth/logout")
    login(client)
    assert (
        client.post("/api/v1/auth/admin/totp/verify", json={"code": code}).status_code == 401
    )  # replayed


def test_enrolment_needs_the_window_the_server_opened_and_only_its_own_session_may_restart_it(
    client, pg
):
    reg(client)
    make_admin(pg)
    login(client)
    other = TestClient(client.app, base_url=BASE)
    login(other)
    assert client.post("/api/v1/auth/admin/totp/begin").status_code == 200
    assert (
        client.post("/api/v1/auth/admin/totp/begin").status_code == 200
    )  # the same session may restart it
    r = other.post(
        "/api/v1/auth/admin/totp/begin"
    )  # a second session (a stolen password) may not overwrite it
    assert r.status_code == 403 and r.json()["error"] == "enrolment_closed"
    pg.execute(
        "UPDATE members.member SET totp_enrol_until = now() - interval '1 minute', totp_enrol_session = NULL, totp_secret_enc = NULL"
    )
    again = client.post("/api/v1/auth/admin/totp/begin")
    assert (
        again.status_code == 403 and again.json()["error"] == "enrolment_closed"
    )  # the window closed


def test_an_admin_promoting_someone_opens_a_window_for_them_and_a_demotion_clears_the_authenticator(
    client, pg
):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)
    two = TestClient(client.app, base_url=BASE)
    reg(two, email="two@example.com")
    tid = next(
        u["id"]
        for u in client.get("/api/v1/auth/admin/users").json()["users"]
        if u["email"] == "two@example.com"
    )
    assert (
        client.post(f"/api/v1/auth/admin/users/{tid}/role", json={"role": "admin"}).status_code
        == 200
    )
    login(two, email="two@example.com")
    assert two.get("/api/v1/auth/me").json()["user"]["enrol_open"] is True
    assert two.post("/api/v1/auth/admin/totp/begin").status_code == 200
    two_secret = two.post("/api/v1/auth/admin/totp/begin").json()["secret"]
    assert (
        two.post(
            "/api/v1/auth/admin/totp/verify", json={"code": pyotp.TOTP(two_secret).now()}
        ).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/auth/admin/users/{tid}/role", json={"role": "member"}).status_code
        == 200
    )  # two admins: allowed
    row = pg.execute(
        "SELECT totp_secret_enc, totp_confirmed_at, totp_enrol_until FROM members.member WHERE role = 'member'"
    ).fetchall()
    assert any(r == (None, None, None) for r in row)


def test_the_ninth_signup_from_one_network_is_refused_before_a_password_is_hashed(
    client, monkeypatch
):
    calls = []
    real = __import__("atlas_platform.members.passwords", fromlist=["x"]).hash_password
    monkeypatch.setattr(
        "atlas_platform.members.api.passwords.hash_password", lambda p: calls.append(1) or real(p)
    )
    for i in range(8):
        assert (
            reg(
                client, email=f"user{i}@example.com", pw=f"a long passphrase number {i}"
            ).status_code
            == 201
        )
        client.cookies.clear()
    n = len(calls)
    assert reg(client, email="user9@example.com").status_code == 429
    assert len(calls) == n  # no hash was made for the refused one


def test_all_member_functions_pin_a_safe_search_path(pg):
    bad = pg.execute(
        "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'members' AND p.prosecdef "
        "AND coalesce(array_to_string(p.proconfig, ','), '') NOT LIKE '%search_path=pg_catalog, members, public, pg_temp%'"
    ).fetchall()
    assert bad == []


def test_enrolment_returns_a_qr_code_that_decodes_to_the_setup_uri(client, pg):
    import io

    import qrcode
    import zxingcpp
    from PIL import Image

    reg(client)
    make_admin(pg)
    login(client)
    r = client.post("/api/v1/auth/admin/totp/begin").json()
    assert (
        r["qr_svg"].lstrip().startswith(("<?xml", "<svg"))
        and "<path" in r["qr_svg"]
        and r["uri"].startswith("otpauth://totp/")
    )
    assert r["secret"] not in r["qr_svg"]  # the drawing holds modules, not the key as text
    buf = io.BytesIO()
    qrcode.make(r["uri"], box_size=8, border=3).save(
        buf, format="PNG"
    )  # same encoder, raster form, so zxing can read it back
    assert zxingcpp.read_barcodes(Image.open(io.BytesIO(buf.getvalue())))[0].text == r["uri"]


def test_the_advertiser_role_is_invite_only_and_taking_it_back_works_and_the_last_admin_rule_still_holds(
    client, pg
):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)
    two = TestClient(client.app, base_url=BASE)
    reg(two, email="two@example.com")
    tid = next(
        u["id"]
        for u in client.get("/api/v1/auth/admin/users").json()["users"]
        if u["email"] == "two@example.com"
    )
    assert (
        client.post(f"/api/v1/auth/admin/users/{tid}/role", json={"role": "advertiser"}).status_code
        == 409
    )  # invite only: no form turns a member into an advertiser (see test_members_advertiser.py)
    adv = pg.execute("INSERT INTO ads.advertiser (name, kind) VALUES ('Acme', 'project') RETURNING id").fetchone()[0]
    assert pg.execute("SELECT members.cli_bind_advertiser('two@example.com', %s)", (adv,)).fetchone()[0] is True
    login(two, email="two@example.com")
    assert two.get("/api/v1/auth/me").json()["user"]["role"] == "advertiser"
    assert (
        two.get("/api/v1/auth/admin/overview").status_code == 403
    )  # an advertiser is not an admin
    assert (
        client.post(f"/api/v1/auth/admin/users/{tid}/role", json={"role": "member"}).status_code
        == 200
    )


def test_the_overview_gives_admins_live_numbers_and_nobody_else(client, pg):
    reg(client)
    assert client.get("/api/v1/auth/admin/overview").status_code == 403  # a plain member
    make_admin(pg)
    login(client)
    assert (
        client.get("/api/v1/auth/admin/overview").status_code == 403
    )  # an admin without the step-up
    enrol(client)
    r = client.get("/api/v1/auth/admin/overview")
    assert r.status_code == 200
    o = r.json()
    assert o["members"]["total"] == 1 and o["members"]["admins"] == 1
    assert (
        {"traffic", "data", "ads", "generated_at"} <= set(o)
        and "datasets" in o["data"]
        and "advertisers" in o["ads"]
    )
    assert "@" not in r.text  # counts and dataset names only: no address


def test_data_coverage_is_admin_only_and_names_tables_without_content(client, pg):
    reg(client)
    assert client.get("/api/v1/auth/admin/data-coverage").status_code == 403  # a plain member
    make_admin(pg)
    login(client)
    enrol(client)
    pg.execute("INSERT INTO intake.drop (id, source, staging_schema, status) VALUES ('cov1', 'macpc', 'intake_cov1', 'staged')")
    for t, n in (("reference_rbi_policy_rates_history", 5), ("reference_brand_new_unmapped_table", 3)):
        pg.execute("INSERT INTO intake.receipt (drop_id, table_name, staging_table, file_sha256, bytes, rows_expected, rows_loaded, classified_as, match_basis, pii_columns, columns, status) "
                   "VALUES ('cov1', %s, %s, 'abc', 1, %s, %s, 'reference', 'family', '{}', '[]', 'ok')", ("reference/" + t, t, n, n))
    r = client.get("/api/v1/auth/admin/data-coverage")
    assert r.status_code == 200 and r.json()["tables"] == 2
    g = {x["group"]: x for x in r.json()["groups"]}
    assert g["housing finance and economy"]["status"] == "read" and g["housing finance and economy"]["rows"] == 5
    assert g["NO DISPOSITION"]["tables"] == 1 and r.json()["groups"][0]["group"] == "NO DISPOSITION"  # the unmapped table is listed first


def test_the_proxy_gate_opens_only_for_an_admin_with_a_fresh_authenticator_code(client, pg):
    assert client.get("/api/v1/auth/gate/admin").status_code == 401  # no session
    reg(client)
    assert client.get("/api/v1/auth/gate/admin").status_code == 403  # a member
    make_admin(pg)
    login(client)
    assert client.get("/api/v1/auth/gate/admin").status_code == 403  # an admin without the step-up
    enrol(client)
    r = client.get("/api/v1/auth/gate/admin")
    assert r.status_code == 204 and r.content == b"" and r.headers["cache-control"] == "no-store"
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/gate/admin").status_code == 401
