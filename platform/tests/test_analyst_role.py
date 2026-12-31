# ruff: noqa: F811, F401
"""The read-only `analyst` staff role (migration 0089): sees the console's read pages, changes nothing, never sees a contact or the audit log.

The gates are pinned from both sides: the exact set of SQL functions on the read-only gate, the exact set of API handlers that pass write=False, and
every other /admin route refusing an analyst whose step-up is fresh.
"""

import inspect
import re

import pytest

from atlas_platform.members import api as members_api
from tests.test_ads_model import adb
from tests.test_console_admin_audit import seed as seed_logs
from tests.test_console_admin_listings import seed_listings
from tests.test_console_admin_read import API, _mounted, admin_client
from tests.test_members import EMAIL, KEY, _env, client, enrol, login, make_admin, reg

RO_FUNCTIONS = {
    "_admin_ro", "admin_attention", "admin_coverage", "admin_data_ops", "admin_expansion", "admin_global_search",
    "admin_import_group", "admin_import_report", "admin_ledger", "admin_listing_facets", "admin_listing_get", "admin_listing_search", "admin_review", "admin_sources",
}  # fmt: skip
# the only API handlers that may pass write=False (read pages and the authenticator enrolment routes)
READ_GETS = ["/admin/ledger", "/admin/sources", "/admin/expansion?area=Ahmedabad", "/admin/coverage?city=Ahmedabad", "/admin/review", "/admin/listings", "/admin/listings/facets",
             "/admin/data-ops", "/admin/attention", "/admin/search?q=ab"]  # fmt: skip


def analyst_client(client, pg):
    reg(client)
    pg.execute("SELECT set_config('atlas.pii_key', %s, false)", (KEY,))
    assert pg.execute("SELECT members.cli_set_role(%s, 'analyst')", (EMAIL,)).fetchone()[0] is True
    login(client)
    enrol(client)  # an analyst enrols an authenticator and steps up exactly like an admin


def test_only_the_pinned_functions_use_the_read_only_gate(pg):
    names = {r[0] for r in pg.execute("SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'members' AND p.prosrc LIKE '%_admin_ro%'")}
    assert names == RO_FUNCTIONS - {"_admin_ro"}
    assert pg.execute("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'members' AND p.proname = '_admin_ro'").fetchone()[0] == 1
    # PUBLIC cannot call the gate itself
    assert not pg.execute("SELECT has_function_privilege('public', 'members._admin_ro(bytea)', 'EXECUTE')").fetchone()[0]


def test_every_ro_function_is_a_pure_read(pg):
    """Run the source of each read-only function through the parser's eyes: no INSERT/UPDATE/DELETE/TRUNCATE inside."""
    for (src,) in pg.execute("SELECT p.prosrc FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'members' AND p.prosrc LIKE '%_admin_ro(p_hash)%' AND p.proname <> '_admin_ro'"):
        assert not re.search(r"\b(INSERT\s+INTO|UPDATE\s+[a-z_]+\.?[a-z_]*\s+SET|DELETE\s+FROM|TRUNCATE\s+(TABLE\s+)?[a-z_]+\.|PERFORM\s+pg_advisory)", src, re.IGNORECASE), src[:120]


def test_only_read_handlers_pass_write_false():
    """Every module of the members package: exactly the two enrolment routes and the shared console read helper may pass write=False."""
    import importlib
    import pkgutil

    import atlas_platform.members as pkg

    found = set()
    for mod in pkgutil.iter_modules(pkg.__path__):
        m = importlib.import_module(f"{pkg.__name__}.{mod.name}")
        for name, fn in inspect.getmembers(m, inspect.isfunction):
            if fn.__module__ == m.__name__ and re.search(r"write=False\)", inspect.getsource(fn)):
                found.add(f"{mod.name}.{name}")
    assert found == {"api.totp_begin", "api.totp_verify", "console_admin_read._read"}


def test_analyst_reads_and_is_refused_everything_else(client, adb):
    seed_listings(adb)
    analyst_client(client, adb)
    for path in READ_GETS:
        assert client.get(API + path).status_code in (200, 404), path
    # every other admin route of every method refuses an analyst with a fresh step-up
    app_paths = {(m, r.path) for r in client.app.routes for m in (getattr(r, "methods", None) or ()) if r.path.startswith(API + "/admin")}
    open_paths = {API + p.split("?")[0] for p in READ_GETS} | {API + "/admin/imports/{batch_id}", API + "/admin/imports/{batch_id}/groups/{group}.csv", API + "/admin/listings/{ref}",
                  API + "/admin/totp/begin", API + "/admin/totp/verify"}  # fmt: skip
    for m, path in sorted(app_paths):
        if path in open_paths:
            continue
        url = re.sub(r"\{[^}]*ref[^}]*\}", "a" * 32, path)
        url = re.sub(r"\{[^}]+\}", "1", url)
        r = client.request(m, url, json={} if m != "GET" else None)
        if r.status_code == 403:
            continue
        # a 404/422 means the handler was not reached (the id or body failed first): then the handler itself must use the fail-closed admin gate
        endpoint = next(x.endpoint for x in client.app.routes if x.path == path and m in (getattr(x, "methods", None) or ()))
        src = inspect.getsource(endpoint)
        assert r.status_code in (404, 422) and "_admin(conn" in src and "write=False" not in src, (m, path, r.status_code)
    assert client.get(API + "/admin/audit-log").status_code == 403
    assert client.get(API + "/admin/users").status_code == 403
    assert client.get("/api/v1/auth/gate/admin").status_code == 403


def test_analyst_never_sees_listing_contacts_and_cannot_reveal(client, adb):
    ref = seed_listings(adb)
    analyst_client(client, adb)
    body = client.get(API + f"/admin/listings/{ref}").json()
    assert body["contacts"] == [] and body["contacts_hidden"] is True
    assert "A Seller" not in str(body) and "9876543210" not in str(body)
    cid = adb.execute("SELECT id FROM pii.listing_contact LIMIT 1").fetchone()[0]
    r = client.post(API + f"/admin/listings/contacts/{cid}/reveal", json={"reason": "just curious here"})
    assert r.status_code == 403


def test_analyst_session_is_short_like_an_admin_and_stale_step_up_is_refused(client, adb):
    analyst_client(client, adb)
    hours = adb.execute("SELECT extract(epoch FROM (expires_at - now())) / 3600 FROM members.session ORDER BY expires_at DESC LIMIT 1").fetchone()[0]
    assert hours <= 9
    adb.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    assert client.get(API + "/admin/listings").status_code == 403


def test_admin_grants_and_revokes_analyst_cleanly(client, adb):
    other = "analyst-to-be@example.com"
    reg(client, email=other)
    client.cookies.clear()
    admin_client(client, adb)  # the admin, stepped up
    mid = adb.execute("SELECT id FROM members.member WHERE email_hash = hmac(pii._norm('email', %s), pii._key(), 'sha256')", (other,)).fetchone()[0]
    r = client.post(API + f"/admin/users/{mid}/role", json={"role": "analyst"})
    assert r.status_code == 200
    row = adb.execute("SELECT role, totp_confirmed_at, totp_enrol_until IS NOT NULL FROM members.member WHERE id = %s", (mid,)).fetchone()
    assert row[0] == "analyst" and row[1] is None and row[2] is True
    assert adb.execute("SELECT count(*) FROM members.session WHERE member_id = %s", (mid,)).fetchone()[0] == 0
    assert client.post(API + f"/admin/users/{mid}/role", json={"role": "member"}).status_code == 200
    assert adb.execute("SELECT totp_enrol_until, totp_confirmed_at FROM members.member WHERE id = %s", (mid,)).fetchone() == (None, None)
    assert adb.execute("SELECT count(*) FROM members.member WHERE role = 'admin'").fetchone()[0] == 1


def test_analyst_cannot_change_roles_or_promote_self(client, adb):
    analyst_client(client, adb)
    me = adb.execute("SELECT id FROM members.member ORDER BY id DESC LIMIT 1").fetchone()[0]
    r = client.post(API + f"/admin/users/{me}/role", json={"role": "admin"})
    assert r.status_code == 403
    assert adb.execute("SELECT role FROM members.member WHERE id = %s", (me,)).fetchone()[0] == "analyst"


def test_search_hides_members_from_an_analyst(client, adb):
    analyst_client(client, adb)
    body = client.get(API + "/admin/search?q=ab").json()
    assert body["members"] == []


def test_analyst_csv_exports_carry_no_contact_columns(client, adb):
    analyst_client(client, adb)
    for path in ("/admin/imports/11111111-1111-4111-8111-111111111111/groups/new.csv",):
        r = client.get(API + path)
        assert r.status_code in (200, 404), path
        assert "9876543210" not in r.text
