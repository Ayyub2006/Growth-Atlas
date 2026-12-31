"""Admin login, sessions, CSRF and per-admin DB roles (Plan 2 Task 4).

These tests COMMIT (a separate connection per admin role cannot see an uncommitted transaction), so
they use their own names and clean up after themselves.
"""

import time
from pathlib import Path

import psycopg
import pyotp
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from atlas_platform.admin.app import AdminConfig, create_admin_app
from atlas_platform.admin.auth import (
    create_admin,
    db_password,
    store_db_password,
)
from tests.conftest import ns_name, ns_role

PII_KEY = "test-key-0123456789"
PASSWORD = "correct horse battery"
AUTH_ROLE = ns_role("atlas_admin_auth_test")
_AUTH_PW = "auth-test-only-not-a-secret"
NAME = ns_name("alicetest")


def _drop_role(conn, role):
    exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
    if exists:
        conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


@pytest.fixture(scope="session")
def auth_dsn(migrated):
    with psycopg.connect(migrated, autocommit=True) as conn:
        _drop_role(conn, AUTH_ROLE)
        conn.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE atlas_admin_auth").format(
                sql.Identifier(AUTH_ROLE), sql.Literal(_AUTH_PW)
            )
        )
    return make_conninfo(migrated, user=AUTH_ROLE, password=_AUTH_PW)


@pytest.fixture
def env_file(tmp_path):
    return tmp_path / ".env"


@pytest.fixture
def totp_key():
    from cryptography.fernet import Fernet

    return Fernet.generate_key().decode()


@pytest.fixture
def admin(migrated, env_file, totp_key):
    """A committed admin 'alicetest' with its own DB role; removed afterwards."""
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("DELETE FROM admin_user WHERE name=%s", (NAME,))
        _drop_role(conn, f"admin_{NAME}")
        uri = create_admin(conn, NAME, PASSWORD, env_file, totp_key)
    yield {"uri": uri, "secret": pyotp.parse_uri(uri).secret}
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("DELETE FROM admin_user WHERE name=%s", (NAME,))
        conn.execute("DELETE FROM admin_login_failure")
        _drop_role(conn, f"admin_{NAME}")


@pytest.fixture
def config(migrated, auth_dsn, env_file, totp_key, admin):
    base = make_conninfo(migrated, user=None, password=None)
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("DELETE FROM admin_login_failure")
    return AdminConfig(
        auth_dsn=auth_dsn, base_dsn=base, totp_key=totp_key, pii_key=PII_KEY, env_file=env_file
    )


@pytest.fixture
def client(config):
    with TestClient(create_admin_app(config), base_url="https://testserver") as c:
        yield c


def code(admin, offset=0):
    return pyotp.TOTP(admin["secret"]).at(int(time.time()) + offset)


def login(client, admin, password=PASSWORD, totp=None, user=NAME):
    return client.post(
        "/admin/login",
        data={"username": user, "password": password, "totp": totp or code(admin)},
        follow_redirects=False,
    )


def test_good_login_sets_a_hardened_session_cookie(client, admin):
    r = login(client, admin)
    assert r.status_code == 303 and r.headers["location"] == "/admin/"
    cookie = r.headers["set-cookie"].lower()
    for flag in ("httponly", "secure", "samesite=strict", "max-age=28800"):
        assert flag in cookie
    assert client.get("/admin/session").json()["admin"] == NAME


def test_wrong_password_is_401_and_says_nothing_specific(client, admin):
    r = login(client, admin, password="wrong password here")
    assert r.status_code == 401 and r.json() == {"error": "invalid_credentials"}
    assert login(client, admin, user="nobodyhere").json() == {"error": "invalid_credentials"}


def test_totp_more_than_one_step_off_is_401_but_one_step_is_ok(client, admin):
    assert login(client, admin, totp=code(admin, -90)).status_code == 401
    assert login(client, admin, totp=code(admin, 90)).status_code == 401
    assert login(client, admin, totp=code(admin, -30)).status_code == 303


def test_a_used_totp_code_cannot_be_replayed(client, admin):
    used = code(admin)
    assert login(client, admin, totp=used).status_code == 303
    assert login(client, admin, totp=used).status_code == 401


def test_unauthenticated_requests_are_401(client):
    assert client.get("/admin/session").status_code == 401
    assert client.post("/admin/contacts/1/reveal", data={"reason": "x"}).status_code == 401


def test_five_failures_lock_the_user_even_from_a_new_ip(config, admin):
    for _ in range(5):
        with TestClient(
            create_admin_app(config), base_url="https://testserver", client=("10.0.0.1", 1)
        ) as c:
            assert login(c, admin, password="bad password 123").status_code == 401
    with TestClient(
        create_admin_app(config), base_url="https://testserver", client=("10.0.0.99", 1)
    ) as other_ip:
        assert login(other_ip, admin).status_code == 429  # right credentials, still locked


def test_five_failures_lock_the_ip_across_usernames(config, admin):
    with TestClient(
        create_admin_app(config), base_url="https://testserver", client=("10.0.0.2", 1)
    ) as c:
        for n in range(5):
            assert login(c, admin, user=f"ghost{n}").status_code == 401
        assert login(c, admin).status_code == 429
    with TestClient(
        create_admin_app(config), base_url="https://testserver", client=("10.0.0.3", 1)
    ) as clean_ip:
        assert login(clean_ip, admin).status_code == 303


def test_post_without_csrf_token_is_403_and_with_it_passes(client, admin):
    login(client, admin)
    assert client.post("/admin/contacts/1/reveal", data={"reason": "audit"}).status_code == 403
    wrong = client.post(
        "/admin/contacts/1/reveal", data={"reason": "audit"}, headers={"X-CSRF-Token": "nope"}
    )
    assert wrong.status_code == 403
    token = client.get("/admin/session").json()["csrf_token"]
    ok = client.post(
        "/admin/contacts/999999999/reveal",
        data={"reason": "audit"},
        headers={"X-CSRF-Token": token},
    )
    assert ok.status_code == 404  # past CSRF; the contact does not exist


def _contact(migrated):
    """Commit a contact and return (entity_id, contact_id); uses the superuser key session."""
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("SELECT set_config('atlas.pii_key', %s, false)", (PII_KEY,))
        conn.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
            "VALUES ('adm_t','adm_t','asking_price','{locality}') ON CONFLICT DO NOTHING"
        )
        eid = conn.execute(
            "INSERT INTO entity(source_id, source_key) VALUES ('adm_t', %s) "
            "ON CONFLICT (source_id, source_key) DO UPDATE SET source_key=EXCLUDED.source_key "
            "RETURNING id",
            (f"k{time.time_ns()}",),
        ).fetchone()[0]
        cid = conn.execute(
            "SELECT pii.put_contact(%s,'adm_t','phone','+91 98765 43210','dedupe',current_date)",
            (eid,),
        ).fetchone()[0]
    return eid, cid


def _cleanup_contact(migrated, eid):
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("SELECT pii.erase_entity(%s,'rollback')", (eid,))
        conn.execute("DELETE FROM entity WHERE id=%s", (eid,))


def test_reading_a_contact_logs_this_admins_own_db_role(client, admin, migrated):
    eid, cid = _contact(migrated)
    try:
        login(client, admin)
        token = client.get("/admin/session").json()["csrf_token"]
        r = client.post(
            f"/admin/contacts/{cid}/reveal",
            data={"reason": "ad outreach check"},
            headers={"X-CSRF-Token": token},
        )
        assert r.status_code == 200 and r.json()["value"] == "+91 98765 43210"
        assert r.headers["cache-control"] == "no-store"
        with psycopg.connect(migrated, autocommit=True) as conn:
            who = conn.execute(
                "SELECT who, reason FROM pii.access_log WHERE contact_id=%s", (cid,)
            ).fetchall()
        assert who == [(f"admin_{NAME}", "ad outreach check")]
    finally:
        _cleanup_contact(migrated, eid)


def test_empty_reason_is_400_and_logs_nothing(client, admin, migrated):
    eid, cid = _contact(migrated)
    try:
        login(client, admin)
        token = client.get("/admin/session").json()["csrf_token"]
        for reason in ("", "   "):
            r = client.post(
                f"/admin/contacts/{cid}/reveal",
                data={"reason": reason},
                headers={"X-CSRF-Token": token},
            )
            assert r.status_code == 400
        with psycopg.connect(migrated, autocommit=True) as conn:
            n = conn.execute(
                "SELECT count(*) FROM pii.access_log WHERE contact_id=%s", (cid,)
            ).fetchone()[0]
        assert n == 0
    finally:
        _cleanup_contact(migrated, eid)


def test_logout_ends_the_session(client, admin):
    login(client, admin)
    token = client.get("/admin/session").json()["csrf_token"]
    assert client.post("/admin/logout", headers={"X-CSRF-Token": token}).status_code == 200
    assert client.get("/admin/session").status_code == 401


def test_deactivated_admin_loses_the_session(client, admin, migrated):
    login(client, admin)
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("UPDATE admin_user SET active=false WHERE name=%s", (NAME,))
    assert client.get("/admin/session").status_code == 401


def test_expired_session_is_rejected(client, admin, migrated):
    login(client, admin)
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("UPDATE admin_session SET expires_at = now() - interval '1 second'")
    assert client.get("/admin/session").status_code == 401


def test_session_connection_is_the_admins_own_role_not_the_service_role(client, admin, config):
    login(client, admin)
    assert client.get("/admin/whoami").json() == {"session_user": f"admin_{NAME}"}


def test_totp_secret_is_encrypted_at_rest(admin, migrated):
    with psycopg.connect(migrated, autocommit=True) as conn:
        stored = bytes(
            conn.execute(
                "SELECT totp_secret_enc FROM admin_user WHERE name=%s", (NAME,)
            ).fetchone()[0]
        )
        pw_hash = conn.execute("SELECT pw_hash FROM admin_user WHERE name=%s", (NAME,)).fetchone()[
            0
        ]
    assert admin["secret"].encode() not in stored
    assert pw_hash.startswith("$argon2") and PASSWORD not in pw_hash


def test_db_password_lives_only_in_the_env_file_and_is_never_printed(env_file, admin, capsys):
    pw = db_password(NAME, env_file)
    assert pw and len(pw) >= 32
    assert oct(env_file.stat().st_mode & 0o777) == "0o600"
    assert f"ADMIN_DB_PW_{NAME.upper()}=" in env_file.read_text()
    assert pw not in admin["uri"]
    out = capsys.readouterr()
    assert pw not in out.out + out.err


def test_admin_login_role_is_a_member_of_atlas_admin_only(admin, migrated):
    with psycopg.connect(migrated, autocommit=True) as conn:
        groups = {
            r[0]
            for r in conn.execute(
                "SELECT g.rolname FROM pg_auth_members m JOIN pg_roles g ON g.oid=m.roleid "
                "JOIN pg_roles u ON u.oid=m.member WHERE u.rolname=%s",
                (f"admin_{NAME}",),
            )
        }
        can_login = conn.execute(
            "SELECT rolcanlogin, rolsuper FROM pg_roles WHERE rolname=%s", (f"admin_{NAME}",)
        ).fetchone()
    assert groups == {"atlas_admin"} and can_login == (True, False)


def test_admin_role_cannot_read_admin_credentials(config, admin, env_file, migrated):
    dsn = make_conninfo(migrated, user=f"admin_{NAME}", password=db_password(NAME, env_file))
    with psycopg.connect(dsn, autocommit=True) as conn:
        for table in ("admin_user", "admin_session", "pii.contact"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT 1 FROM {table}")


def test_create_admin_refuses_a_weak_password_a_bad_name_and_a_duplicate(
    migrated, env_file, totp_key, admin
):
    with psycopg.connect(migrated, autocommit=True) as conn:
        with pytest.raises(ValueError, match="password"):
            create_admin(conn, "bobtest", "short", env_file, totp_key)
        with pytest.raises(ValueError, match="name"):
            create_admin(conn, "Bob; DROP", PASSWORD, env_file, totp_key)
        with pytest.raises(ValueError, match="exists"):
            create_admin(conn, NAME, PASSWORD, env_file, totp_key)


def test_store_db_password_replaces_an_existing_line(tmp_path):
    f = tmp_path / ".env"
    f.write_text("OTHER=1\nADMIN_DB_PW_ZED=old\n")
    store_db_password(f, "zed", "new-value")
    assert f.read_text() == "OTHER=1\nADMIN_DB_PW_ZED=new-value\n"
    assert db_password("zed", f) == "new-value"
    assert db_password("nobody", Path(f)) is None


def test_missing_config_fails_fast(monkeypatch):
    for var in ("ADMIN_AUTH_DATABASE_URL", "ADMIN_DB_BASE_URL", "ADMIN_TOTP_KEY", "ATLAS_PII_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(RuntimeError, match="ADMIN_AUTH_DATABASE_URL"):
        AdminConfig.from_env()


def test_admin_create_cli_prints_the_totp_uri_once_and_never_the_db_password(
    migrated, env_file, totp_key, monkeypatch
):
    from typer.testing import CliRunner

    from atlas_platform.cli import app

    name = ns_name("clitest")
    monkeypatch.setenv("DATABASE_URL", migrated)
    monkeypatch.setenv("ADMIN_TOTP_KEY", totp_key)
    try:
        r = CliRunner().invoke(
            app,
            ["admin-create", name, "--env-file", str(env_file)],
            input=f"{PASSWORD}\n{PASSWORD}\n",
        )
        assert r.exit_code == 0, r.output
        assert "otpauth://totp/" in r.output
        pw = db_password(name, env_file)
        assert pw and pw not in r.output and PASSWORD not in r.output
        again = CliRunner().invoke(
            app,
            ["admin-create", name, "--env-file", str(env_file)],
            input=f"{PASSWORD}\n{PASSWORD}\n",
        )
        assert again.exit_code == 2 and "exists" in again.output
    finally:
        with psycopg.connect(migrated, autocommit=True) as conn:
            conn.execute("DELETE FROM admin_user WHERE name=%s", (name,))
            _drop_role(conn, f"admin_{name}")
