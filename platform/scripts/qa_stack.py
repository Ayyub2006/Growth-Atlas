#!/usr/bin/env python3
"""Local QA stack (dev only, never on the server): a scratch database with every migration and the seeds, the Admin portal on :8101 and the Advertiser portal on :8102,
with a QA admin (password + authenticator), a QA advertiser and a little demo data, so every screen can be opened and screenshotted.
Needs the unit-test Postgres (TEST_ADMIN_URL). Prints the logins, then serves until stopped. Test credentials only; nothing here touches production."""

import os
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pyotp
import uvicorn
from cryptography.fernet import Fernet
from psycopg import sql
from psycopg.conninfo import make_conninfo

from atlas_platform import districts, locality, migrate, series
from atlas_platform.admin.app import AdminConfig, create_admin_app
from atlas_platform.admin.auth import create_admin
from atlas_platform.portal.app import PortalConfig, create_portal_app

DB = "atlas_qa"
AUTH_ROLE, AUTH_PW = "atlas_admin_auth_qa", "qa-auth-only"
PORTAL_ROLE, PORTAL_PW = "atlas_portal_qa", "qa-portal-only"
ADMIN_NAME, PASSWORD = "qaadmin", "correct horse battery"
PII_KEY, DATA_KEY = "qa-pii-key-0123456789", "qa-portal-key-0123456789"
SEEDS = Path(__file__).parents[1] / "seeds"


def main() -> None:
    admin_url = os.environ["TEST_ADMIN_URL"]
    with psycopg.connect(admin_url, autocommit=True) as a:
        a.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        a.execute(f"CREATE DATABASE {DB}")
    base = make_conninfo(admin_url, dbname=DB)
    env_file = Path(tempfile.mkdtemp()) / ".env"
    key = Fernet.generate_key().decode()
    with psycopg.connect(base, autocommit=True) as c:
        c.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        migrate.apply(c)
        series.load_sources(c, SEEDS / "sources.yaml")
        locality.seed_gazetteer(c, SEEDS / "gazetteer" / "ahmedabad.yaml")
        districts.seed_districts(c, SEEDS / "gazetteer" / "gujarat_districts.yaml")
        for role, pw, member in ((AUTH_ROLE, AUTH_PW, "atlas_admin_auth"), (PORTAL_ROLE, PORTAL_PW, "atlas_portal")):
            c.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role))) if False else None
            if not c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                c.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE {}").format(sql.Identifier(role), sql.Literal(pw), sql.Identifier(member)))
        uri = create_admin(c, ADMIN_NAME, PASSWORD, env_file, key)
        totp = pyotp.parse_uri(uri).secret
        # a broker advertiser with an owner login, one draft ad and one approved ad with a placement, and a lead
        c.execute("SELECT set_config('atlas.portal_key', %s, false)", (DATA_KEY,))
        adv = c.execute("INSERT INTO ads.advertiser (name, kind) VALUES ('QA Realty (broker)', 'broker') RETURNING id").fetchone()[0]
        c.execute(
            "INSERT INTO ads.advertiser_user (advertiser_id, email, pw_hash) VALUES (%s, 'qa-advertiser@example.com', crypt(%s, gen_salt('bf', 4)))", (adv, PASSWORD)
        )
        for status, head in (("draft", "Spacious 3 BHK, Bopal"), ("approved", "Ready to move, Shela")):
            ad = c.execute(
                "INSERT INTO ads.ad (advertiser_id, kind, slot, headline, body, cta_url, rera_agent_no, agent_verified_at, status) "
                "VALUES (%s,'broker','strip',%s,'Ready to move','https://example.com/x','A/GJ/9', CASE WHEN %s='approved' THEN now() END, %s) RETURNING id",
                (adv, head, status, status),
            ).fetchone()[0]
            if status == "approved":
                lo, hi = date.today(), date.today() + timedelta(days=7)
                c.execute("INSERT INTO ads.placement (ad_id, page_path, slot, during) VALUES (%s,'gujarat/ahmedabad/bopal','strip',daterange(%s,%s))", (ad, lo, hi))
        c.execute("INSERT INTO portal.lead_crm (advertiser_id, ad_id, notes, status) VALUES (%s,%s,'Asked about 3 BHK','new')", (adv, ad))
    admin_app = create_admin_app(
        AdminConfig(auth_dsn=make_conninfo(base, user=AUTH_ROLE, password=AUTH_PW), base_dsn=make_conninfo(base, user=None, password=None), totp_key=key, pii_key=PII_KEY, env_file=env_file)
    )
    portal_app = create_portal_app(PortalConfig(dsn=make_conninfo(base, user=PORTAL_ROLE, password=PORTAL_PW), data_key=DATA_KEY, asset_dir=tempfile.mkdtemp()))
    for app, port in ((admin_app, 8101), (portal_app, 8102)):
        cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", proxy_headers=False)
        threading.Thread(target=uvicorn.Server(cfg).run, daemon=True).start()
    print(f"QA admin   http://127.0.0.1:8101/admin/login  user={ADMIN_NAME}  password={PASSWORD}  totp-secret={totp}", flush=True)
    print(f"QA advertiser http://127.0.0.1:8102/advertiser/login  email=qa-advertiser@example.com  password={PASSWORD}", flush=True)
    sys.stdout.flush()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
