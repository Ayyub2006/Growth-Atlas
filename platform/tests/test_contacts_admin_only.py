# ruff: noqa: F811, F401  (pytest fixtures imported from another test module)
"""Nash 2026-12-10: contact details exist ONLY in the admin console, never for a visitor or anywhere on the site, no exceptions.

Three independent guards: (1) the database role every public route runs as cannot read any contact table; (2) no published/public view or function
depends on a contact table; (3) the only source files that mention a contact table are the vault migrations, the admin routes and the loader."""

import re
from pathlib import Path

import pytest
from psycopg import errors

from tests.test_ads_model import adb

SRC = Path(__file__).resolve().parents[1] / "src" / "atlas_platform"
CONTACT_TABLES = ("pii.contact", "pii.listing_contact")
ALLOWED = {  # the only files allowed to name a contact table
    "members/console_admin_read.py",
    "members/console_admin_write.py",
    "intake/merge_listing_detail.py",
}


@pytest.mark.parametrize("table", CONTACT_TABLES)
def test_public_role_cannot_read_a_contact_table(adb, table):
    adb.execute("SET LOCAL ROLE atlas_public")
    with pytest.raises(errors.InsufficientPrivilege), adb.transaction():
        adb.execute(f"SELECT 1 FROM {table} LIMIT 1")
    adb.execute("RESET ROLE")


def test_no_view_or_published_object_depends_on_a_contact_table(adb):
    rows = adb.execute(
        """SELECT DISTINCT v.oid::regclass::text FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid JOIN pg_class v ON v.oid = r.ev_class
           WHERE d.refobjid IN ('pii.contact'::regclass, 'pii.listing_contact'::regclass) AND v.relkind IN ('v', 'm')"""
    ).fetchall()
    assert rows == [], f"a view reads a contact table: {rows}"
    assert adb.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'published' AND column_name ~* '(phone|mobile|email|contact_value)'").fetchone()[0] == 0


def test_only_the_admin_vault_code_names_a_contact_table():
    offenders = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        if rel in ALLOWED:
            continue
        text = path.read_text(encoding="utf-8")
        if re.search(r"pii\.(listing_)?contact\b|put_listing_contact|admin_listing_contact_reveal", text):
            offenders.append(rel)
    assert offenders == [], f"contact tables are named outside the admin vault code: {offenders}"
