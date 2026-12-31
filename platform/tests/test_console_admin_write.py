# ruff: noqa: F811, F401
"""Console parity slice B: admin writes that run importer/publish/locality/ads code on the ops role, plus contact reveal.

Every route is proven four ways: anonymous 401, non-admin 403, stale step-up 403, cross-origin 403; the database refuses ops_authorize on its own;
a refused write leaves no audit row; a committed write leaves exactly one. The ops connection is replaced by a savepoint on the test connection
running as atlas_console_ops, so the role's real grants are exercised (not the owner's).
"""

import csv
import io
import re
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas_platform import locality, series
from atlas_platform.members import console_admin_write as cw
from tests.test_ads_model import ad, advertiser, approve
from tests.test_guard import COLS, MAPPING, row
from tests.test_members import BASE, EMAIL, KEY, _env, client, enrol, login, make_admin, reg

API = "/api/v1/auth"
SEEDS = Path(__file__).parents[1] / "seeds"
SRC = "square_yards"
REAL_OPS = cw.ops_connection  # captured before the autouse fixture replaces it
BATCH = "00000000-0000-0000-0000-000000000001"


@pytest.fixture(autouse=True)
def _ops(pg, monkeypatch, client):
    """Replace the ops connection with a savepoint on the test connection, running as the real ops role."""

    @contextmanager
    def fake_ops():
        try:
            with pg.transaction():
                pg.execute("SET LOCAL ROLE atlas_console_ops")
                yield pg
        finally:
            pg.execute("RESET ROLE")

    monkeypatch.setattr(cw, "ops_connection", fake_ops)
    client.app.include_router(cw.router)
    cw._reveals.clear()


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    mapping = MAPPING | {"area_basis": "basis"}
    from psycopg.types.json import Jsonb

    pg.execute(
        "UPDATE source_registry SET enabled=true, routes = jsonb_set(routes, '{mapping}', %s) WHERE id=%s",
        (Jsonb(mapping), SRC),
    )
    return pg


def admin_client(client, pg):
    reg(client)
    make_admin(pg)
    login(client)
    enrol(client)


def logs(pg):
    return pg.execute(
        "SELECT route, target, detail, actor_member_id FROM members.admin_write_log ORDER BY id"
    ).fetchall()


def csv_bytes(rows, extra_cols=()):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=[*COLS, "basis", *extra_cols], extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "basis": "carpet"})
    return out.getvalue().encode()


def upload(client, data, source=SRC, name="f.csv", ctype="text/csv", query=None, headers=None):
    q = {"source_id": source, "date_known": "no"} | (query or {})
    h = {"Origin": BASE, "X-Import-Filename": name, "Content-Type": ctype} | (headers or {})
    return client.post(f"{API}/admin/imports", params=q, content=data, headers=h)


ROUTES = [
    ("/admin/refresh", {}),
    (f"/admin/sources/{SRC}/enabled", {"value": "off"}),
    ("/admin/review/resolve", {"raw_name": "x", "action": "reject", "city_area_id": 1}),
    (f"/admin/imports/{BATCH}/commit", {}),
    (f"/admin/imports/{BATCH}/rollback", {}),
    ("/admin/contacts/1/reveal", {"reason": "dispute"}),
    ("/admin/pilot/advertisers", {"name": "A", "kind": "broker", "email": "a@x.example"}),
    ("/admin/pilot/creatives/1/verify-agent", {"confirm": True}),
    ("/admin/pilot/creatives/1/approve", {}),
    ("/admin/pilot/creatives/1/reject", {"reason": "no"}),
    ("/admin/pilot/bookings", {"ad_id": 1, "page": "x", "start": "2027-01-04"}),
]


def post_route(client, path, body, **kw):
    return client.post(f"{API}{path}", json=body, **kw)


@pytest.mark.parametrize(("path", "body"), ROUTES)
def test_every_route_refuses_anonymous_member_stale_stepup_and_cross_origin(client, pg, path, body):
    assert post_route(client, path, body).status_code == 401  # nobody signed in
    reg(client)
    assert post_route(client, path, body).status_code == 403  # a plain member
    make_admin(pg)
    login(client)
    enrol(client)
    evil = post_route(client, path, body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"] == "bad_origin"
    pg.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    stale = post_route(client, path, body)
    assert stale.status_code == 403 and stale.json()["error"] == "step_up_required"
    assert logs(pg) == []


def test_the_database_itself_refuses_ops_authorize_without_a_fresh_admin_session(client, pg):
    admin_client(client, pg)
    h = pg.execute("SELECT token_hash FROM members.session").fetchone()[0]
    pg.execute("SET LOCAL ROLE atlas_console_ops")
    assert (
        pg.execute("SELECT members.ops_authorize(%s, 'POST /x', 't', '{}')", (h,)).fetchone()[0] > 0
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"), pg.transaction():
        pg.execute("SELECT members.ops_authorize(%s, 'POST /x', 't', '{}')", (b"\x00" * 32,))
    pg.execute("RESET ROLE")
    pg.execute("UPDATE members.session SET mfa_at = now() - interval '31 minutes'")
    pg.execute("SET LOCAL ROLE atlas_console_ops")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="not allowed"), pg.transaction():
        pg.execute("SELECT members.ops_authorize(%s, 'POST /x', 't', '{}')", (h,))
    pg.execute("RESET ROLE")
    pg.execute("SET LOCAL ROLE atlas_public")  # the public API role cannot call it at all
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="permission denied"),
        pg.transaction(),
    ):
        pg.execute("SELECT members.ops_authorize(%s, 'POST /x', 't', '{}')", (h,))


def test_audit_detail_that_looks_like_a_secret_or_contact_is_refused(client, pg):
    admin_client(client, pg)
    h = pg.execute("SELECT token_hash FROM members.session").fetchone()[0]
    pg.execute("SET LOCAL ROLE atlas_console_ops")
    for bad in (
        '{"email": "a@b.example"}',
        '{"invite_token": "x"}',
        '{"n": {"a": 1}}',
        '{"x": "' + "y" * 201 + '"}',
        "[1]",
    ):
        with (
            pytest.raises(psycopg.errors.InvalidParameterValue, match="audit detail refused"),
            pg.transaction(),
        ):
            pg.execute("SELECT members.ops_authorize(%s, 'POST /x', 't', %s::jsonb)", (h, bad))


def test_without_the_ops_dsn_every_ops_route_answers_503_and_changes_nothing(
    client, pg, seeded, monkeypatch
):
    admin_client(client, pg)
    monkeypatch.setattr(cw, "ops_connection", REAL_OPS)  # the real one, with CONSOLE_OPS_DSN unset
    monkeypatch.delenv("CONSOLE_OPS_DSN", raising=False)
    r = post_route(client, f"/admin/sources/{SRC}/enabled", {"value": "off"})
    assert r.status_code == 503 and r.json()["error"] == "ops_unavailable"
    assert (
        pg.execute("SELECT enabled FROM source_registry WHERE id=%s", (SRC,)).fetchone()[0] is True
    )
    assert logs(pg) == []


# ── source on/off, refresh
def test_switching_a_source_off_suppresses_and_audits_in_one_transaction(client, pg, seeded):
    admin_client(client, pg)
    r = post_route(client, f"/admin/sources/{SRC}/enabled", {"value": "off"})
    assert (
        r.status_code == 200
        and r.json()["enabled"] is False
        and r.json()["refresh"] in ("done", "failed")
    )
    assert (
        pg.execute("SELECT enabled FROM source_registry WHERE id=%s", (SRC,)).fetchone()[0] is False
    )
    (entry,) = logs(pg)
    assert (
        entry[0] == "POST /admin/data/sources/enabled"
        and entry[1] == SRC
        and entry[2] == {"enabled": "off"}
    )
    run = pg.execute("SELECT requested_by FROM publish_run ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert run == f"member:{entry[3]}"  # the refresh names the person, not the shared role
    assert (
        post_route(client, f"/admin/sources/{SRC}/enabled", {"value": "on"}).json()["enabled"]
        is True
    )


def test_unknown_source_is_404_and_leaves_no_audit_row(client, pg, seeded):
    admin_client(client, pg)
    assert post_route(client, "/admin/sources/no-such/enabled", {"value": "off"}).status_code == 404
    assert post_route(client, "/admin/sources/bad id!/enabled", {"value": "off"}).status_code == 400
    assert (
        post_route(client, f"/admin/sources/{SRC}/enabled", {"value": "maybe"}).status_code == 422
    )
    assert logs(pg) == []


def test_a_failed_refresh_is_recorded_and_the_suppression_stays(client, pg, seeded, monkeypatch):
    admin_client(client, pg)

    def boom(_conn):
        raise RuntimeError("x")

    monkeypatch.setattr(cw.publish, "publish", boom)
    r = post_route(client, f"/admin/sources/{SRC}/enabled", {"value": "off"})
    assert r.status_code == 200 and r.json()["refresh"] == "failed"
    assert pg.execute(
        "SELECT status, reason FROM publish_run ORDER BY id DESC LIMIT 1"
    ).fetchone() == ("failed", "RuntimeError")
    assert (
        pg.execute("SELECT enabled FROM source_registry WHERE id=%s", (SRC,)).fetchone()[0] is False
    )
    assert len(logs(pg)) == 1


def test_refresh_now_is_audited(client, pg, seeded):
    admin_client(client, pg)
    r = post_route(client, "/admin/refresh", {})
    assert r.status_code == 200 and r.json()["refresh"] == "done"
    assert [e[0] for e in logs(pg)] == ["POST /admin/data/refresh"]


def test_a_json_body_is_required_so_a_form_post_cannot_trigger_a_write(client, pg, seeded):
    admin_client(client, pg)
    assert client.post(f"{API}/admin/refresh", data={"a": "b"}).status_code == 422
    assert client.post(f"{API}/admin/refresh").status_code == 422
    assert logs(pg) == []


# ── imports
def test_upload_commit_rollback_and_double_clicks_apply_once(client, pg, seeded):
    admin_client(client, pg)
    r = upload(client, csv_bytes([row("U1"), row("U2")]))
    assert r.status_code == 200 and r.json()["rows_in"] == 2
    bid = r.json()["batch_id"]
    op, outcome = pg.execute(
        "SELECT operator, outcome FROM import_ledger WHERE batch_id=%s", (bid,)
    ).fetchone()
    assert outcome == "staged" and re.fullmatch(r"member:\d+", op)
    assert (
        upload(client, csv_bytes([row("U1"), row("U2")])).status_code == 200
    )  # a re-upload of the same bytes is ledgered, not an error
    assert post_route(client, f"/admin/imports/{bid}/commit", {}).status_code == 200
    n = pg.execute("SELECT count(*) FROM entity WHERE first_batch=%s", (bid,)).fetchone()[0]
    assert n == 2
    again = post_route(client, f"/admin/imports/{bid}/commit", {})  # the double click
    assert again.status_code == 409 and again.json()["error"] == "wrong_state"
    assert pg.execute("SELECT count(*) FROM entity WHERE first_batch=%s", (bid,)).fetchone()[0] == n
    assert post_route(client, f"/admin/imports/{bid}/rollback", {}).status_code == 200
    assert (
        pg.execute("SELECT outcome FROM import_ledger WHERE batch_id=%s", (bid,)).fetchone()[0]
        == "rolled_back"
    )
    assert post_route(client, f"/admin/imports/{bid}/rollback", {}).status_code == 409
    routes = [e[0] for e in logs(pg)]
    assert (
        routes.count("POST /admin/data/imports/commit") == 1
        and routes.count("POST /admin/data/imports/rollback") == 1
    )  # refusals leave no row
    assert post_route(client, f"/admin/imports/{BATCH}/commit", {}).status_code == 404


def test_upload_rules_size_extension_content_origin_and_mapping(client, pg, seeded, monkeypatch):
    admin_client(client, pg)
    good = csv_bytes([row("V1")])
    assert upload(client, good, name="f.xlsx").status_code == 415
    assert (
        upload(client, good, name="../../etc/passwd.csv").status_code == 415
    )  # no path from the user
    assert upload(client, good, ctype="application/zip").status_code == 415
    assert upload(client, b"PK\x03\x04binary").status_code == 415
    assert upload(client, b"a,b\n\x00,1\n").status_code == 415
    assert upload(client, b"\xff\xfe\x00bad").status_code == 415
    assert upload(client, b"   ").status_code == 415
    assert upload(client, good, source="bad id!").status_code == 400
    assert upload(client, good, source="no-mapping-src").status_code == 400
    assert upload(client, good, headers={"Origin": "https://evil.example"}).status_code == 403
    no_origin = client.post(
        f"{API}/admin/imports",
        params={"source_id": SRC},
        content=good,
        headers={"X-Import-Filename": "f.csv", "Content-Type": "text/csv"},
    )
    assert no_origin.status_code == 403  # a non-JSON write must name its origin
    monkeypatch.setenv("ATLAS_MAX_IMPORT_BYTES", "1000")
    big = upload(client, b"x" * (1000 + cw.UPLOAD_HEADROOM + 1))
    assert big.status_code == 413
    in_headroom = upload(
        client, csv_bytes([row(f"W{i}") for i in range(30)])
    )  # over the importer cap, under the headroom: ledgered
    assert in_headroom.status_code == 200 and in_headroom.json()["blocked_reason"].startswith(
        "too_large"
    )
    assert pg.execute("SELECT count(*) FROM staging_row").fetchone()[0] == 0


def test_upload_accepts_the_source_label_the_page_shows(client, pg, seeded):
    admin_client(client, pg)
    r = upload(
        client, csv_bytes([row("L1")]), source="Source B"
    )  # the page lists "Source B", not the registry id
    assert r.status_code == 200 and r.json()["rows_in"] == 1
    assert upload(client, csv_bytes([row("L2")]), source="Source Z").status_code == 400


def test_dated_upload_needs_a_date_and_evidence(client, pg, seeded):
    admin_client(client, pg)
    d = csv_bytes([row("D1")])
    q = {"date_known": "yes"}
    assert upload(client, d, query=q).status_code == 400
    assert (
        upload(
            client,
            d,
            query=q | {"as_of": "2999-01-01", "x": "1"},
            headers={"X-Import-Evidence": "export footer"},
        ).status_code
        == 400
    )
    assert (
        upload(
            client, d, query=q | {"as_of": "2026-11-20"}, headers={"X-Import-Evidence": "no"}
        ).status_code
        == 400
    )
    ok = upload(
        client,
        d,
        query=q | {"as_of": "2026-11-20"},
        headers={"X-Import-Evidence": "export%20footer"},
    )
    assert ok.status_code == 200
    assert pg.execute(
        "SELECT date_basis, evidence_note FROM import_ledger WHERE batch_id=%s",
        (ok.json()["batch_id"],),
    ).fetchone() == ("source_observed", "export footer")


def test_a_contact_column_in_the_mapping_is_a_ledgered_failure_and_no_contact_is_stored_or_logged(
    client, pg, seeded
):
    admin_client(client, pg)
    from psycopg.types.json import Jsonb

    pg.execute(
        "UPDATE source_registry SET routes = jsonb_set(routes, '{mapping}', %s) WHERE id=%s",
        (Jsonb(MAPPING | {"title": "Mobile Number"}), SRC),
    )
    r = upload(client, csv_bytes([row("C1", title="9876543210")], extra_cols=("Mobile Number",)))
    assert r.status_code == 422 and "contact_column_mapped" in r.json()["message"]
    assert pg.execute(
        "SELECT outcome, reason FROM import_ledger ORDER BY created_at DESC LIMIT 1"
    ).fetchone() == ("failed", "contact_column_mapped")
    assert pg.execute("SELECT count(*) FROM staging_row").fetchone()[0] == 0
    assert (
        "9876543210" not in str(logs(pg)) and len(logs(pg)) == 1
    )  # the failed attempt is audited, without content


# ── review
def test_review_assign_and_reject_are_ported_and_audited(client, pg, seeded):
    admin_client(client, pg)
    city = pg.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[0]
    for name in ("Zzyzx Colony", "Qwerty Park"):
        pg.execute(
            "INSERT INTO locality_review(raw_name, city_area_id, source_id) VALUES (%s,%s,%s)",
            (name, city, SRC),
        )
    body = {
        "raw_name": "Zzyzx Colony",
        "action": "assign",
        "city_area_id": city,
        "locality_name": "Bopal",
    }
    assert (
        post_route(client, "/admin/review/resolve", body | {"locality_name": "Nowhere"}).status_code
        == 400
    )
    assert (
        pg.execute("SELECT count(*) FROM locality_review WHERE raw_name='Zzyzx Colony'").fetchone()[
            0
        ]
        == 1
    )  # a refusal changes nothing
    assert (
        post_route(client, "/admin/review/resolve", body | {"city_area_id": None}).status_code
        == 400
    )
    ok = post_route(client, "/admin/review/resolve", body)
    assert ok.status_code == 200 and ok.json()["attached"] == 0 and ok.json()["refresh"] == "done"
    assert (
        pg.execute(
            "SELECT count(*) FROM locality_alias WHERE alias_spaced='zzyzx colony'"
        ).fetchone()[0]
        == 1
    )
    assert (
        pg.execute("SELECT count(*) FROM locality_review WHERE raw_name='Zzyzx Colony'").fetchone()[
            0
        ]
        == 0
    )
    rej = post_route(
        client,
        "/admin/review/resolve",
        {"raw_name": "Qwerty Park", "action": "reject", "city_area_id": city},
    )
    assert rej.status_code == 200 and "refresh" not in rej.json()
    assert (
        pg.execute("SELECT rejected_by FROM locality_reject WHERE alias_spaced='qwerty park'")
        .fetchone()[0]
        .startswith("member:")
    )
    assert [e[2] for e in logs(pg)] == [{"action": "assign"}, {"action": "reject"}]


# ── contact reveal
def make_contact(pg, value="9876543210"):
    pg.execute("SELECT set_config('atlas.pii_key', %s, false)", (KEY,))
    ent = pg.execute(
        "INSERT INTO entity(source_id, source_key, first_seen, last_seen) VALUES (%s,'k1',current_date,current_date) RETURNING id",
        (SRC,),
    ).fetchone()[0]
    return pg.execute(
        "SELECT pii.put_contact(%s, %s, 'phone', %s, 'dedupe', current_date)", (ent, SRC, value)
    ).fetchone()[0]


def test_reveal_returns_the_value_and_logs_the_member_in_both_logs_without_the_value(
    client, pg, seeded
):
    cid = make_contact(pg)
    admin_client(client, pg)
    assert post_route(client, f"/admin/contacts/{cid}/reveal", {"reason": "  "}).status_code == 400
    assert post_route(client, f"/admin/contacts/{cid}/reveal", {"reason": ""}).status_code == 422
    assert (
        post_route(client, "/admin/contacts/99999/reveal", {"reason": "dispute"}).status_code == 404
    )
    r = post_route(client, f"/admin/contacts/{cid}/reveal", {"reason": "seller dispute 14"})
    assert (
        r.status_code == 200
        and r.json() == {"value": "9876543210"}
        and r.headers["cache-control"] == "no-store"
    )
    who, why = pg.execute(
        "SELECT who, reason FROM pii.access_log WHERE contact_id=%s", (cid,)
    ).fetchone()
    (entry,) = logs(pg)
    assert who == f"member:{entry[3]}" and why == "seller dispute 14"
    assert (
        entry[0] == "POST /admin/data/contacts/reveal"
        and entry[1] == str(cid)
        and entry[2] == {"kind": "phone"}
    )
    assert "9876543210" not in str(entry) and "dispute" not in str(entry)


def test_reveal_is_limited_to_ten_a_minute_and_needs_no_ops_connection(
    client, pg, seeded, monkeypatch
):
    cid = make_contact(pg)
    admin_client(client, pg)
    monkeypatch.setattr(
        cw,
        "ops_connection",
        lambda: (_ for _ in ()).throw(AssertionError("reveal must not use the ops role")),
    )
    codes = [
        post_route(client, f"/admin/contacts/{cid}/reveal", {"reason": "r"}).status_code
        for _ in range(11)
    ]
    assert codes == [200] * 10 + [429]


# ── pilot
def staged_ad(pg, kind="broker", status="submitted"):
    adv = advertiser(pg, kind=kind, name="Pilot Co")
    return ad(pg, adv, kind=kind, status=status)


def test_pilot_onboarding_shows_the_invite_once_and_the_audit_has_neither_token_nor_email(
    client, pg, seeded
):
    admin_client(client, pg)
    r = post_route(
        client,
        "/admin/pilot/advertisers",
        {"name": "Sky Builders", "kind": "project", "email": "o@sky.example"},
    )
    assert r.status_code == 200
    token = re.search(r"token=([\w-]+)", r.json()["invite_url"]).group(1)
    assert (
        pg.execute("SELECT actor FROM ads.audit_log WHERE action='onboard'")
        .fetchone()[0]
        .startswith("member:")
    )
    dump = str(logs(pg))
    assert token not in dump and "sky.example" not in dump and "Sky" not in dump
    dup = post_route(
        client,
        "/admin/pilot/advertisers",
        {"name": "Sky 2", "kind": "project", "email": "o@sky.example"},
    )
    assert dup.status_code == 400 and len(logs(pg)) == 2  # the onboard and its invite, nothing from the refusal


def test_pilot_verify_approve_reject_and_blocked_approval(client, pg, seeded):
    admin_client(client, pg)
    a = staged_ad(pg)
    assert (
        post_route(
            client, f"/admin/pilot/creatives/{a}/verify-agent", {"confirm": False}
        ).status_code
        == 400
    )
    assert (
        post_route(client, f"/admin/pilot/creatives/{a}/approve", {}).status_code == 409
    )  # unverified: the database rule refuses, nothing changes
    assert pg.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "submitted"
    assert (
        post_route(
            client, f"/admin/pilot/creatives/{a}/verify-agent", {"confirm": True}
        ).status_code
        == 200
    )
    assert post_route(client, f"/admin/pilot/creatives/{a}/approve", {}).status_code == 200
    assert pg.execute("SELECT status FROM ads.ad WHERE id=%s", (a,)).fetchone()[0] == "approved"
    b = staged_ad(pg)
    assert (
        post_route(client, f"/admin/pilot/creatives/{b}/reject", {"reason": ""}).status_code == 409
    )
    assert (
        post_route(
            client, f"/admin/pilot/creatives/{b}/reject", {"reason": "misleading claim"}
        ).status_code
        == 200
    )
    assert pg.execute("SELECT status, reject_reason FROM ads.ad WHERE id=%s", (b,)).fetchone() == (
        "rejected",
        "misleading claim",
    )
    assert "misleading" not in str(logs(pg))
    assert post_route(client, "/admin/pilot/creatives/999999/approve", {}).status_code == 409


def test_pilot_booking_and_its_conflict(client, pg, seeded):
    admin_client(client, pg)
    adv = advertiser(pg, kind="broker", name="Book Co")
    a = ad(
        pg,
        adv,
        kind="broker",
        status="draft",
        agent_verified_at=datetime.now(UTC),
        agent_verified_by="t",
    )
    approve(pg, a)
    start = date.today() + timedelta(days=60)
    start += timedelta(days=(7 - start.weekday()) % 7)  # a Monday
    body = {"ad_id": a, "page": "/Gujarat/Ahmedabad/Bopal/", "start": start.isoformat(), "weeks": 2}
    first = post_route(client, "/admin/pilot/bookings", body)
    assert first.status_code == 200, first.text
    again = post_route(client, "/admin/pilot/bookings", body)
    assert again.status_code == 409
    assert post_route(client, "/admin/pilot/bookings", body | {"weeks": 99}).status_code == 422
    assert len(logs(pg)) == 1 and logs(pg)[0][1] == f"ad:{a}"
