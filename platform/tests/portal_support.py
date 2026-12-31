"""Shared fixtures for the advertiser portal and pilot-admin tests (Plan 3 Tasks 5 and 6).

Portal tests COMMIT (the portal talks to the database through its own login role, a separate
connection), so they work on broker advertisers (verified by an admin's agent check, no GujRERA row
needed) and truncate the ads tables before and after each test.
"""

import base64
import re
import secrets
from datetime import date, timedelta

import psycopg
import pyotp
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from atlas_platform.portal.app import PortalConfig, create_portal_app
from tests.conftest import ns_role

PORTAL_ROLE = ns_role("atlas_portal_test")
_PORTAL_PW = "portal-test-only-not-a-secret"
PASSWORD = "correct horse battery"
DATA_KEY = "portal-test-data-key-0123456789"  # atlas.portal_key: encrypts TOTP seeds, test only
# The cascade reaches members.member (it links to an advertiser) and from there the append-only members.admin_write_log, whose TRUNCATE trigger refuses.
# Test databases only: run the wipe with triggers off (replica role) so the audit log's guard stays in force everywhere else.
WIPE = (
    "BEGIN; SET LOCAL session_replication_role = replica; "
    "TRUNCATE ads.advertiser, ads.booking_hold, ads.audit_log, ads.delivery_daily, "
    "portal.login_failure RESTART IDENTITY CASCADE; COMMIT"
)


@pytest.fixture(scope="session")
def portal_dsn(migrated):
    """A LOGIN role that is a member of atlas_portal (what the real portal service uses)."""
    with psycopg.connect(migrated, autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (PORTAL_ROLE,)).fetchone():
            conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(PORTAL_ROLE)))
            conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(PORTAL_ROLE)))
        conn.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE atlas_portal").format(
                sql.Identifier(PORTAL_ROLE), sql.Literal(_PORTAL_PW)
            )
        )
    return make_conninfo(migrated, user=PORTAL_ROLE, password=_PORTAL_PW)


@pytest.fixture
def wipe(migrated):
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute(WIPE)
    yield migrated
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute(WIPE)


@pytest.fixture
def su(wipe):
    """A committed (autocommit) superuser connection for arranging data."""
    with psycopg.connect(wipe, autocommit=True) as conn:
        yield conn


def make_advertiser(su, name, *, kind="broker", email=None, totp=False, password=PASSWORD):
    """A committed advertiser with an owner login. Returns a dict (ids, email, password, secret)."""
    email = email or f"{name.lower().replace(' ', '')}@example.com"
    secret = pyotp.random_base32() if totp else None
    su.execute("SELECT set_config('atlas.portal_key', %s, false)", (DATA_KEY,))
    raw = base64.b32decode(secret) if secret else None
    adv = su.execute(
        "INSERT INTO ads.advertiser (name, kind) VALUES (%s, %s) RETURNING id", (name, kind)
    ).fetchone()[0]
    uid = su.execute(
        "INSERT INTO ads.advertiser_user (advertiser_id, email, pw_hash, totp_secret_enc)"
        " VALUES (%s,%s, crypt(%s, gen_salt('bf', 4)),"
        " CASE WHEN %s::bytea IS NULL THEN NULL"
        " ELSE pgp_sym_encrypt_bytea(%s::bytea, current_setting('atlas.portal_key')) END)"
        " RETURNING id",
        (adv, email, password, raw, raw),
    ).fetchone()[0]
    return {"id": adv, "user_id": uid, "email": email, "password": password, "secret": secret}


def make_ad(su, adv, *, slot="strip", status="draft", headline="Spacious flats", **kw):
    """A broker ad (agent number verified so it can be approved); `adv` is make_advertiser's dict."""
    cols = {
        "advertiser_id": adv["id"],
        "kind": "broker",
        "slot": slot,
        "headline": headline,
        "body": "Ready to move",
        "cta_url": "https://example.com/x",
        "rera_agent_no": "A/GJ/9",
        "agent_verified_at": "now()" if status == "approved" else None,
        "status": status,
    }
    cols.update(kw)
    names = ", ".join(cols)
    marks = ", ".join("now()" if v == "now()" else "%s" for v in cols.values())
    vals = tuple(v for v in cols.values() if v != "now()")
    return su.execute(
        f"INSERT INTO ads.ad ({names}) VALUES ({marks}) RETURNING id", vals
    ).fetchone()[0]


def make_placement(su, ad_id, *, page="gujarat/ahmedabad/bopal", slot="strip", days=(0, 7)):
    from atlas_platform.ads.serving import today_ist

    lo = today_ist() + timedelta(days=days[0])
    hi = today_ist() + timedelta(days=days[1])
    return su.execute(
        "INSERT INTO ads.placement (ad_id, page_path, slot, during)"
        " VALUES (%s,%s,%s,daterange(%s,%s)) RETURNING id",
        (ad_id, page, slot, lo, hi),
    ).fetchone()[0]


def make_lead(su, adv, *, notes="", status="new", ad_id=None):
    return su.execute(
        "INSERT INTO portal.lead_crm (advertiser_id, ad_id, notes, status)"
        " VALUES (%s,%s,%s,%s) RETURNING id",
        (adv["id"], ad_id, notes, status),
    ).fetchone()[0]


@pytest.fixture
def make_client(portal_dsn, tmp_path, wipe):
    """Factory: a TestClient on the portal app (https, so Secure cookies travel)."""
    clients = []

    def build(ip="10.1.0.1"):
        cfg = PortalConfig(dsn=portal_dsn, data_key=DATA_KEY, asset_dir=str(tmp_path / "assets"))
        c = TestClient(create_portal_app(cfg), base_url="https://testserver", client=(ip, 5000))
        c.__enter__()
        clients.append(c)
        return c

    yield build
    for c in clients:
        c.__exit__(None, None, None)


def csrf_of(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html) or re.search(
        r'name="csrf-token" content="([^"]+)"', html
    )
    assert m, "no csrf token in page"
    return m.group(1)


def sign_in(client, adv, *, code=None, password=None):
    page = client.get("/advertiser/login")
    data = {
        "email": adv["email"],
        "password": password or adv["password"],
        "totp": code or "",
        "csrf_token": csrf_of(page.text),
    }
    return client.post("/advertiser/login", data=data, follow_redirects=False)


def signed_in(make_client, adv, ip="10.1.0.1"):
    c = make_client(ip)
    r = sign_in(c, adv, code=pyotp.TOTP(adv["secret"]).now() if adv["secret"] else None)
    assert r.status_code == 303, r.text
    token = csrf_of(c.get("/advertiser/").text)
    return c, token


def new_session(su, adv) -> str:
    """Open a session row directly (for DB-level tests); returns the raw session token."""
    token = secrets.token_urlsafe(32)
    su.execute(
        "INSERT INTO portal.session (token_hash, user_id, csrf_token, expires_at)"
        " VALUES (digest(%s, 'sha256'), %s, 'csrf', now() + interval '1 hour')",
        (token, adv["user_id"]),
    )
    return token


def invite(su, adv, token="invite-token-for-test-0123456789abcdef"):
    """Turn the advertiser's owner login into a pending invite with this one-time token."""
    su.execute(
        "UPDATE ads.advertiser_user SET pw_hash=NULL, totp_secret_enc=NULL,"
        " invite_hash=digest(%s,'sha256'), invite_expires=now()+interval '7 days' WHERE id=%s",
        (token, adv["user_id"]),
    )
    return token


def monday(offset_weeks=1) -> date:
    from atlas_platform.ads.serving import today_ist

    d = today_ist() + timedelta(weeks=offset_weeks)
    return d - timedelta(days=d.weekday())


@pytest.fixture
def bopal_published(su):
    """A COMMITTED Gujarat/Ahmedabad/Bopal area chain, for tests whose connections are not one transaction."""
    from tests.test_pilot_admin import publish_page

    publish_page(su, "gujarat/ahmedabad/bopal")
    yield
