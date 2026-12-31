import hashlib
import os
from datetime import date

import psycopg
import pytest

TEST_DB = os.environ.get("ATLAS_TEST_DB", "atlas_test")  # own name = no clash with parallel runs


def role_suffix() -> str:
    """Postgres roles are cluster-wide, so two suites on one server (different ATLAS_TEST_DB)
    would clobber each other's passwords. Every test-created role carries this suffix."""
    return hashlib.sha1(TEST_DB.encode()).hexdigest()[:6]


def ns_role(base: str) -> str:
    """A namespaced role name, e.g. admin_alice_3fa9c1."""
    return f"{base}_{role_suffix()}"


def ns_name(base: str) -> str:
    """A namespaced name for places that allow only [a-z0-9] (admin user names)."""
    return f"{base}{role_suffix()}"


def _drop_namespaced_roles(admin_url: str) -> None:
    """Drop every role of this suite (clean slate at start, nothing left behind at the end)."""
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    with psycopg.connect(admin_url, autocommit=True) as admin:
        roles = [
            r[0]
            for r in admin.execute(
                "SELECT rolname FROM pg_roles WHERE rolname LIKE %s", ("%" + role_suffix(),)
            ).fetchall()
        ]
        dbs = [
            r[0]
            for r in admin.execute(
                "SELECT datname FROM pg_database WHERE datname IN (%s, %s)",
                (TEST_DB, TEST_DB + "_portal"),
            ).fetchall()
        ]
    for db in dbs:  # a role must own nothing and hold no privilege in any database first
        with psycopg.connect(make_conninfo(admin_url, dbname=db), autocommit=True) as conn:
            for role in roles:
                conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
    with psycopg.connect(admin_url, autocommit=True) as admin:
        for role in roles:
            admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def _test_dsn() -> str:
    return os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/" + TEST_DB


@pytest.fixture(scope="session")
def test_dsn() -> str:
    with psycopg.connect(os.environ["TEST_ADMIN_URL"], autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    with psycopg.connect(_test_dsn(), autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    _drop_namespaced_roles(os.environ["TEST_ADMIN_URL"])  # leftovers of a crashed run
    yield _test_dsn()
    _drop_namespaced_roles(os.environ["TEST_ADMIN_URL"])


@pytest.fixture
def db(test_dsn):
    conn = psycopg.connect(test_dsn)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture(scope="session")
def migrated(test_dsn):
    from atlas_platform import migrate

    with psycopg.connect(test_dsn, autocommit=True) as conn:
        migrate.apply(conn)
    return test_dsn


@pytest.fixture
def pg(migrated):
    """Migrated test DB; everything the test writes is rolled back."""
    conn = psycopg.connect(migrated)
    conn.execute("SELECT set_config('atlas.pii_key', 'test-key-0123456789', false)")
    conn.commit()
    conn.execute("SELECT 1")  # stay inside a transaction so conn.transaction() is a savepoint
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


API_TEST_ROLE = ns_role("atlas_api_test")
_API_TEST_PW = "api-test-only-not-a-secret"


@pytest.fixture(scope="session")
def public_login_dsn(migrated):
    """A LOGIN role that is a member of atlas_public (what the real API service uses)."""
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    with psycopg.connect(migrated, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (API_TEST_ROLE,))
        if exists.fetchone() is None:
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE atlas_public").format(
                    sql.Identifier(API_TEST_ROLE), sql.Literal(_API_TEST_PW)
                )
            )
    return make_conninfo(migrated, user=API_TEST_ROLE, password=_API_TEST_PW)


# Every importer.stage() call states its date basis; most tests use a known collection date.
OBSERVED = {
    "date_basis": "source_observed",
    "acquired_at": date(2026, 12, 31),  # on or after every as-of date the tests use
    "evidence_note": "test fixture",
}


@pytest.fixture(autouse=True)
def _ad_token_key(monkeypatch):
    """Ad view tokens are HMAC-signed with a key from the environment (never committed)."""
    monkeypatch.setenv("ATLAS_AD_TOKEN_KEY", "test-only-ad-token-key-0123456789")


@pytest.fixture(autouse=True)
def _commercial_live_in_tests(monkeypatch):
    """Existing ads/accounts suites test the commercial surfaces ON; tests of the data-public scope turn it off."""
    monkeypatch.setenv("COMMERCIAL_LIVE", "true")


@pytest.fixture(autouse=True)
def _fresh_api_cache():
    """The API reuses heavy aggregates for a short time; every test starts and ends with an empty cache so data a test inserts is always read."""
    from atlas_platform.api.routes import clear_api_cache

    clear_api_cache()
    yield
    clear_api_cache()


@pytest.fixture(autouse=True)
def _fresh_console_write_limits():
    """The console write caps are per process; every test starts with empty buckets so one test's requests never throttle the next."""
    from atlas_platform.members import console_api

    console_api._writes.clear()
    console_api._ip_writes.clear()
    yield
