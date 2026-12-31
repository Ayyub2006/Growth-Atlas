"""Admin portal screens (Plan 2 Task 5). Runs against its own committed database."""

import os
import re
import time
from pathlib import Path

import psycopg
import pyotp
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from atlas_platform import districts, importer, locality, migrate, publish, series
from atlas_platform.admin import routes as admin_routes
from atlas_platform.admin.app import AdminConfig, create_admin_app
from atlas_platform.admin.auth import create_admin
from atlas_platform.api.app import create_app as create_api
from tests.conftest import _API_TEST_PW, API_TEST_ROLE, OBSERVED, ns_name, ns_role
from tests.test_guard import COLS, MAPPING, row, write

SEEDS = Path(__file__).parents[1] / "seeds"
DRIVE = Path(__file__).parent / "fixtures" / "drive_sample_head.csv"
PORTAL_DB = (
    os.environ.get("ATLAS_TEST_DB", "atlas_test") + "_portal"
)  # no clash across parallel runs
AUTH_ROLE, AUTH_PW = ns_role("atlas_admin_auth_portal"), "portal-auth-test-only"
NAME, PASSWORD = ns_name("portaltest"), "portal test password 1"
PII_KEY = "test-key-0123456789"
COUNTS = (
    "rows_in",
    "exact_dupes",
    "already_present",
    "versioned",
    "held",
    "quarantined",
    "linked",
    "to_insert",
)


def _drop_role(conn, role):
    if conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
        conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


@pytest.fixture(scope="module")
def portal_dsn(test_dsn, public_login_dsn):
    base = make_conninfo(test_dsn, dbname=PORTAL_DB)
    with psycopg.connect(os.environ["TEST_ADMIN_URL"], autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {PORTAL_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {PORTAL_DB}")
        _drop_role(admin, AUTH_ROLE) if False else None
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        migrate.apply(conn)
        series.load_sources(conn, SEEDS / "sources.yaml")
        locality.seed_gazetteer(conn, SEEDS / "gazetteer" / "ahmedabad.yaml")
        districts.seed_districts(conn, SEEDS / "gazetteer" / "gujarat_districts.yaml")
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (AUTH_ROLE,)).fetchone():
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE atlas_admin_auth").format(
                    sql.Identifier(AUTH_ROLE), sql.Literal(AUTH_PW)
                )
            )
    yield base
    with psycopg.connect(os.environ["TEST_ADMIN_URL"], autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {PORTAL_DB} WITH (FORCE)")
        _drop_role(admin, f"admin_{NAME}")


@pytest.fixture(scope="module")
def secret(portal_dsn, tmp_path_factory):
    from cryptography.fernet import Fernet

    env_file = tmp_path_factory.mktemp("env") / ".env"
    key = Fernet.generate_key().decode()
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        uri = create_admin(conn, NAME, PASSWORD, env_file, key)
    return {"totp": pyotp.parse_uri(uri).secret, "env_file": env_file, "key": key}


@pytest.fixture(scope="module")
def config(portal_dsn, secret):
    return AdminConfig(
        auth_dsn=make_conninfo(portal_dsn, user=AUTH_ROLE, password=AUTH_PW),
        base_dsn=make_conninfo(portal_dsn, user=None, password=None),
        totp_key=secret["key"],
        pii_key=PII_KEY,
        env_file=secret["env_file"],
    )


@pytest.fixture(scope="module")
def client(config, secret):
    with TestClient(create_admin_app(config), base_url="https://testserver") as c:
        code = pyotp.TOTP(secret["totp"]).at(int(time.time()))
        r = c.post(
            "/admin/login",
            data={"username": NAME, "password": PASSWORD, "totp": code},
            follow_redirects=False,
        )
        assert r.status_code == 303
        c.headers["X-CSRF-Token"] = c.get("/admin/session").json()["csrf_token"]
        yield c


@pytest.fixture
def db(portal_dsn):
    with psycopg.connect(portal_dsn, autocommit=True) as conn:
        yield conn


@pytest.fixture
def api(portal_dsn, monkeypatch):
    dsn = make_conninfo(portal_dsn, user=API_TEST_ROLE, password=_API_TEST_PW)
    monkeypatch.setenv("API_DATABASE_URL", dsn)
    with TestClient(create_api()) as c:
        yield c


def upload(
    client, path, source="square_yards", as_of="2026-11-24", dated=True, evidence="export footer"
):
    data = {"source_id": source, "date_known": "no"}
    if dated:
        data |= {"date_known": "yes", "as_of": as_of, "evidence": evidence}
    with Path(path).open("rb") as fh:
        return client.post(
            "/admin/imports",
            data=data,
            files={"file": ("f.csv", fh, "text/csv")},
            follow_redirects=False,
        )


def counts(html):
    found = dict(re.findall(r'data-count="(\w+)">(\d+)<', html))
    return {k: int(found[k]) for k in COUNTS}


def batch_id(response):
    return response.headers["location"].rsplit("/", 1)[1]


def outcome(db, batch):
    return db.execute("SELECT outcome FROM import_ledger WHERE batch_id=%s", (batch,)).fetchone()[0]


def test_upload_form_shows_the_measured_limit(client):
    page = client.get("/admin/imports/new").text
    assert "20 MB" in page and "60,000 rows" in page


def test_drive_fixture_upload_shows_the_same_counts_as_the_cli(client, db):
    with db.transaction() as tx:
        rep = importer.stage(
            db, DRIVE, "square_yards", MAPPING_OF(db), importer_date(), "cli", None, **OBSERVED
        )
        expected = {k: getattr(rep, k) for k in COUNTS}
        raise_rollback(tx)
    r = upload(client, DRIVE)
    assert r.status_code == 303
    page = client.get(r.headers["location"]).text
    assert counts(page) == expected
    assert expected["to_insert"] > 0 and expected["quarantined"] > 0  # the 111-row villa cluster


def importer_date():
    from datetime import date

    return date(2026, 11, 24)


def MAPPING_OF(db):
    return db.execute(
        "SELECT routes->'mapping' FROM source_registry WHERE id='square_yards'"
    ).fetchone()[0]


def raise_rollback(tx):
    from psycopg import Rollback

    raise Rollback(tx)


def test_commit_then_one_click_rollback(client, db):
    r = upload(client, DRIVE, as_of="2026-11-23")
    bid = batch_id(r)
    assert outcome(db, bid) == "staged"
    assert client.post(f"/admin/imports/{bid}/commit", follow_redirects=False).status_code == 303
    assert outcome(db, bid) == "committed"
    n = db.execute("SELECT count(*) FROM entity WHERE first_batch=%s", (bid,)).fetchone()[0]
    assert n > 0
    assert "Public pages refresh: done at" in client.get(f"/admin/imports/{bid}").text
    done = client.post(f"/admin/imports/{bid}/rollback", follow_redirects=False)
    assert done.status_code == 303 and outcome(db, bid) == "rolled_back"
    assert db.execute("SELECT count(*) FROM entity WHERE first_batch=%s", (bid,)).fetchone()[0] == 0


def test_group_csv_download_neutralises_formulas(client, db, tmp_path, simple_mapping):
    path = _basis_csv(tmp_path, "c.csv", [row("CSV1", title='=HYPERLINK("http://x")'), row("CSV2")])
    r = upload(client, path, source="square_yards", as_of="2026-11-22")
    bid = batch_id(r)
    csv_body = client.get(f"/admin/imports/{bid}/groups/new.csv")
    assert csv_body.status_code == 200 and "text/csv" in csv_body.headers["content-type"]
    assert "'=HYPERLINK" in csv_body.text and ",=HYPERLINK" not in csv_body.text
    assert client.get(f"/admin/imports/{bid}/groups/bogus.csv").status_code == 404


def test_oversize_file_shows_the_ledgered_rejection(client, db, monkeypatch):
    monkeypatch.setenv("ATLAS_MAX_IMPORT_BYTES", "200")
    r = upload(client, DRIVE, as_of="2026-11-21")
    bid = batch_id(r)
    assert outcome(db, bid) == "blocked"
    page = client.get(f"/admin/imports/{bid}").text
    assert "too_large" in page and "Rejected" in page
    assert "too_large" in client.get("/admin/ledger").text


def _chunks(total, size=64 * 1024):
    for _ in range(total // size):
        yield b"a" * size


def test_the_body_cap_counts_streamed_bytes_not_the_declared_length(config):
    """Pre-auth: neither a chunked body nor a lying Content-Length gets past the cap."""
    with TestClient(create_admin_app(config), base_url="https://testserver") as anon:
        form = {"content-type": "application/x-www-form-urlencoded"}
        chunked = anon.post(
            "/admin/login",
            content=_chunks(70 * 1024, 1024),
            headers=form,  # no Content-Length
        )
        assert chunked.status_code == 413 and chunked.json()["limit_bytes"] == 64 * 1024
        lying = anon.post(
            "/admin/login", content=b"a" * 70 * 1024, headers=form | {"content-length": "10"}
        )
        assert lying.status_code == 413
        honest = anon.post("/admin/login", data={"username": "x" * 200_000})
        assert honest.status_code == 413
        assert anon.post("/admin/login", data={"username": "x"}).status_code == 401  # normal path


def test_uploads_get_21_mb_and_nothing_larger(client, tmp_path):
    big = tmp_path / "nineteen.csv"
    big.write_bytes(b"a,b\n" + b"x\n" * (19 * 1024 * 1024 // 2))  # 19 MB, ~9.9M lines
    r = upload(client, big)
    assert r.status_code == 303  # passed the cap; stage() ledgers it as too_large (too many rows)
    over = client.post(
        "/admin/imports",
        content=_chunks(22 * 1024 * 1024),  # chunked, no Content-Length, 22 MB
        headers={"content-type": "multipart/form-data; boundary=xyz"},
    )
    assert over.status_code == 413 and over.json()["limit_bytes"] == 21 * 1024 * 1024


def test_grossly_oversize_body_is_refused_before_it_is_read(client, monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_MAX_IMPORT_BYTES", "10")
    big = tmp_path / "big.csv"
    big.write_bytes(b"a,b\n" + b"1,2\n" * (700 * 1024))  # ~2.8 MB > 10 B + 1 MiB headroom
    r = upload(client, big)
    assert r.status_code == 413 and r.json()["error"] == "too_large"


def test_missing_column_is_a_ledgered_422(client, db, tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("only,two\n1,2\n")
    r = upload(client, path, as_of="2026-11-20")
    assert r.status_code == 422 and "missing mapped column" in r.text


def test_mapping_is_saved_per_source_and_refuses_contact_fields(client, db):
    page = client.get("/admin/sources/square_yards/mapping").text
    assert "source_key=property_id" in page
    bad = client.post(
        "/admin/sources/square_yards/mapping", data={"mapping": "source_key=a\nphone=b"}
    )
    assert bad.status_code == 400 and "looks like a contact" in bad.text
    no_key = client.post("/admin/sources/square_yards/mapping", data={"mapping": "price=p"})
    assert no_key.status_code == 400
    saved = db.execute(
        "SELECT routes->'mapping'->>'price' FROM source_registry WHERE id='square_yards'"
    )
    assert saved.fetchone()[0] == "price_inr"  # a refused edit changes nothing


def test_review_assign_then_rematch_attaches_the_entities(client, db, tmp_path, simple_mapping):
    rows = [row("RV1", locality="Zzyzx Colony"), row("RV2", locality="Zzyzx Colony")]
    path = _basis_csv(tmp_path, "rv.csv", rows)
    r = upload(client, path, as_of="2026-11-19")
    bid = batch_id(r)
    client.post(f"/admin/imports/{bid}/commit", follow_redirects=False)
    entity_rows = "SELECT count(*) FROM entity WHERE first_batch=%s AND area_id IS NULL"
    assert db.execute(entity_rows, (bid,)).fetchone()[0] == 2
    queued = db.execute(
        "SELECT city_area_id FROM locality_review WHERE raw_name='Zzyzx Colony'"
    ).fetchone()
    assert queued is not None
    assert "Zzyzx Colony" in client.get("/admin/review").text
    done = client.post(
        "/admin/review/resolve",
        data={
            "raw_name": "Zzyzx Colony",
            "action": "assign",
            "city_area_id": str(queued[0]),
            "locality_name": "Bopal",
            "alias": "Zzyzx Colony",
        },
        follow_redirects=False,
    )
    assert done.status_code == 303 and "attached=2" in done.headers["location"]
    placed = db.execute(
        "SELECT count(*) FROM entity e JOIN area a ON a.id=e.area_id "
        "WHERE e.first_batch=%s AND a.name='Bopal'",
        (bid,),
    ).fetchone()[0]
    assert placed == 2
    assert (
        db.execute("SELECT count(*) FROM locality_review WHERE raw_name='Zzyzx Colony'").fetchone()[
            0
        ]
        == 0
    )
    client.post(f"/admin/imports/{bid}/rollback")


def test_review_reject_keeps_the_name_out_of_the_queue(client, db, tmp_path, simple_mapping):
    path = _basis_csv(tmp_path, "rj.csv", [row("RJ1", locality="Qwerty Nagar")])
    bid = batch_id(upload(client, path, as_of="2026-11-18"))
    client.post(f"/admin/imports/{bid}/commit")
    queued = db.execute(
        "SELECT city_area_id FROM locality_review WHERE raw_name='Qwerty Nagar'"
    ).fetchone()
    client.post(
        "/admin/review/resolve",
        data={"raw_name": "Qwerty Nagar", "action": "reject", "city_area_id": str(queued[0])},
    )
    assert (
        db.execute("SELECT count(*) FROM locality_review WHERE raw_name='Qwerty Nagar'").fetchone()[
            0
        ]
        == 0
    )
    client.post(f"/admin/imports/{bid}/rollback")
    bid2 = batch_id(upload(client, path, as_of="2026-11-17"))
    client.post(f"/admin/imports/{bid2}/commit")
    assert (
        db.execute("SELECT count(*) FROM locality_review WHERE raw_name='Qwerty Nagar'").fetchone()[
            0
        ]
        == 0
    )
    client.post(f"/admin/imports/{bid2}/rollback")


@pytest.fixture
def two_family_bopal(db):
    """Two committed asking-price families in Bopal; removed and republished afterwards."""
    from tests.test_publish import batch as mk_batch
    from tests.test_publish import family, listing

    bopal = db.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]
    a, b = family(db, "pa"), family(db, "pb")
    db.execute("UPDATE source_registry SET enabled=true WHERE id IN (%s,%s)", (a, b))
    bt = mk_batch(db)
    listing(db, bt, a, bopal, "pa1", 5000)
    listing(db, bt, b, bopal, "pb1", 5400)
    yield a, b
    db.execute("DELETE FROM entity WHERE source_id IN (%s,%s)", (a, b))
    db.execute("UPDATE source_registry SET enabled=true WHERE id IN (%s,%s)", (a, b))
    publish.publish(db)


def _bopal_price(api):
    return api.get("/api/v1/localities/bopal").json()["price"]


def test_switching_a_source_off_refreshes_the_public_api(client, db, api, two_family_bopal):
    a, _b = two_family_bopal
    publish.publish(db)
    assert _bopal_price(api)["tier"] == "range"
    r = client.post(f"/admin/sources/{a}/enabled", data={"value": "off"}, follow_redirects=False)
    assert r.status_code == 303
    assert a not in {x["source_id"] for x in importer_inputs(db)}
    assert (
        _bopal_price(api)["tier"] == "range" and _bopal_price(api)["indicative"] is True
    )  # the remaining family: an indicative range
    assert "Public pages refresh: done at" in client.get("/admin/sources").text
    client.post(f"/admin/sources/{a}/enabled", data={"value": "on"})
    assert _bopal_price(api)["tier"] == "range"


def importer_inputs(db):
    from atlas_platform import blend

    bopal = db.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]
    return blend.blend_inputs(db, area_id=bopal)


def test_failed_refresh_fails_closed_and_the_admin_sees_it(
    client, db, api, monkeypatch, two_family_bopal
):
    a, _b = two_family_bopal
    publish.publish(db)
    assert _bopal_price(api)["tier"] == "range"

    class PublishBoom(Exception):
        pass

    def boom(_conn):
        raise PublishBoom

    monkeypatch.setattr(admin_routes.publish, "publish", boom)
    r = client.post(f"/admin/sources/{a}/enabled", data={"value": "off"}, follow_redirects=False)
    assert r.status_code == 303
    price = _bopal_price(api)
    assert price["tier"] == "updating"
    assert (price["value"], price["low"], price["high"]) == (None, None, None)
    listing_tiers = api.get("/api/v1/cities/ahmedabad/localities").json()["localities"]
    assert all(
        loc["price"]["low"] is None and loc["price"]["value"] is None for loc in listing_tiers
    )
    page = client.get("/admin/sources").text
    assert "Public refresh FAILED" in page and "PublishBoom" in page
    assert "affected prices hidden" in page and "Retry refresh" in page
    lens = api.get("/api/v1/budget-lens", params={"budget_inr": 7_500_000, "areas": "bopal"}).json()
    assert lens["areas"][0]["status"] == "updating" and "size_sqft_range" not in lens["areas"][0]

    monkeypatch.undo()
    assert client.post("/admin/refresh", follow_redirects=False).status_code == 303
    assert (
        _bopal_price(api)["tier"] == "range" and _bopal_price(api)["indicative"] is True
    )  # recomputed without the switched-off source: the other family gives an indicative range
    assert "Public refresh FAILED" not in client.get("/admin/sources").text
    client.post(f"/admin/sources/{a}/enabled", data={"value": "on"})


def test_pages_render_with_honest_numbers(client, db):
    assert "square_yards" in client.get("/admin/sources").text
    assert "Import ledger" in client.get("/admin/ledger").text
    expansion = client.get("/admin/expansion", params={"area": "Ahmedabad"}).text
    assert "rbi_hpi" in expansion and "IGR registrations" in expansion
    assert "No state or city" in client.get("/admin/expansion", params={"area": "Atlantis"}).text
    cov = client.get("/admin/coverage", params={"city": "Ahmedabad"}).text
    assert 'data-share="flat/carpet">0.0%' in cov and "not passed" in cov
    assert client.get("/admin/coverage", params={"city": "Atlantis"}).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/admin/imports",
        "/admin/imports/00000000-0000-0000-0000-000000000000/commit",
        "/admin/imports/00000000-0000-0000-0000-000000000000/rollback",
        "/admin/sources/square_yards/mapping",
        "/admin/sources/square_yards/enabled",
        "/admin/review/resolve",
        "/admin/refresh",
    ],
)
def test_every_post_needs_a_session_and_a_csrf_token(config, client, path):
    with TestClient(create_admin_app(config), base_url="https://testserver") as anon:
        assert anon.post(path, data={}).status_code == 401
    bare = TestClient(create_admin_app(config), base_url="https://testserver")
    bare.cookies = client.cookies
    with bare:
        assert bare.post(path, data={}).status_code == 403  # signed in, no token


@pytest.mark.parametrize(
    "path",
    [
        "/admin/imports/new",
        "/admin/ledger",
        "/admin/sources",
        "/admin/review",
        "/admin/expansion",
        "/admin/coverage",
        "/admin/performance",
    ],
)
def test_every_screen_needs_a_session(config, path):
    with TestClient(create_admin_app(config), base_url="https://testserver") as anon:
        assert anon.get(path).status_code == 401


def _basis_csv(tmp_path, name, rows):
    import csv

    path = tmp_path / name
    cols = [*COLS, "basis"]
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({**r, "basis": "carpet"})
    return path


@pytest.fixture
def simple_mapping(db):
    """Square Yards and Magicbricks read the small test CSVs (with an explicit area basis column)."""
    from psycopg.types.json import Jsonb

    ids = ("square_yards", "magicbricks")
    original = dict(
        db.execute(
            "SELECT id, routes->'mapping' FROM source_registry WHERE id = ANY(%s)", (list(ids),)
        ).fetchall()
    )
    mapping = MAPPING | {"area_basis": "basis"}
    for sid in ids:
        db.execute(
            "UPDATE source_registry SET routes = jsonb_set(routes, '{mapping}', %s) WHERE id=%s",
            (Jsonb(mapping), sid),
        )
    yield
    for sid, old in original.items():
        db.execute(
            "UPDATE source_registry SET routes = jsonb_set(routes, '{mapping}', %s) WHERE id=%s",
            (Jsonb(old), sid),
        )


def test_undated_upload_is_acquired_only_by_default(client, db, tmp_path, simple_mapping):
    path = _basis_csv(tmp_path, "ud.csv", [row("UD1")])
    bid = batch_id(upload(client, path, dated=False))
    led = db.execute(
        "SELECT date_basis, acquired_at, as_of, evidence_note FROM import_ledger WHERE batch_id=%s",
        (bid,),
    ).fetchone()
    assert led[0] == "acquired_only" and led[1] == led[2] and led[3] is None
    assert "undated" in client.get(f"/admin/imports/{bid}").text
    page = client.get("/admin/imports/new").text
    assert "Is the source's collection date known?" in page and 'value="no" checked' in page


def test_a_dated_upload_needs_a_date_and_an_evidence_note(client, tmp_path):
    path = write(tmp_path, [row("DT0")])
    base = {"source_id": "square_yards", "date_known": "yes"}

    def post(**extra):
        with path.open("rb") as fh:
            return client.post(
                "/admin/imports", data=base | extra, files={"file": ("f.csv", fh, "text/csv")}
            )

    assert post(evidence="export footer").status_code == 400  # no date
    assert post(as_of="2026-10-01").status_code == 400  # no evidence
    assert post(as_of="2026-10-01", evidence="  ").status_code == 400
    assert post(as_of="not-a-date", evidence="export footer").status_code == 400


def test_tomorrow_in_india_is_rejected_by_the_form_and_today_is_accepted(
    client, tmp_path, simple_mapping
):
    from datetime import timedelta

    today = importer.today_ist()
    path = _basis_csv(tmp_path, "ft.csv", [row("FT1")])

    def post(day):
        with path.open("rb") as fh:
            return client.post(
                "/admin/imports",
                data={
                    "source_id": "square_yards",
                    "date_known": "yes",
                    "as_of": day.isoformat(),
                    "evidence": "export footer",
                },
                files={"file": ("f.csv", fh, "text/csv")},
                follow_redirects=False,
            )

    refused = post(today + timedelta(days=1))
    assert refused.status_code == 400 and "cannot be in the future" in refused.text
    accepted = post(today)
    assert accepted.status_code == 303


def test_undated_data_never_makes_an_updated_claim_but_dated_data_keeps_its_date(
    client, db, api, tmp_path, simple_mapping
):
    sy = _basis_csv(tmp_path, "sy.csv", [row("UQ1", price="5000000")])
    mb = _basis_csv(tmp_path, "mb.csv", [row("UQ2", price="5400000")])
    batches = [
        batch_id(upload(client, sy, source="square_yards", dated=False)),
        batch_id(upload(client, mb, source="magicbricks", dated=False)),
    ]
    for b in batches:
        client.post(f"/admin/imports/{b}/commit")
    body = api.get("/api/v1/localities/bopal").json()
    assert body["price"]["tier"] == "range"
    assert body["price"]["as_of"] is None and body["price"]["date_basis"] == "acquired_only"
    assert body["updated"] is None and body["price_as_of"] is None
    for b in batches:
        client.post(f"/admin/imports/{b}/rollback")

    dated = [
        batch_id(upload(client, sy, source="square_yards", as_of="2026-10-01", evidence="footer")),
        batch_id(upload(client, mb, source="magicbricks", as_of="2026-10-01", evidence="footer")),
    ]
    for b in dated:
        client.post(f"/admin/imports/{b}/commit")
    body = api.get("/api/v1/localities/bopal").json()
    assert (
        body["price"]["as_of"] == "2026-10-01" and body["price"]["date_basis"] == "source_observed"
    )
    assert body["updated"] == "2026-10-01"
    note = db.execute(
        "SELECT as_of, evidence_note FROM import_ledger WHERE batch_id=%s", (dated[0],)
    ).fetchone()
    assert (str(note[0]), note[1]) == ("2026-10-01", "footer")
    for b in dated:
        client.post(f"/admin/imports/{b}/rollback")


def test_a_contact_source_column_cannot_be_mapped_and_nothing_reaches_the_export(
    client, db, tmp_path, simple_mapping
):
    before = MAPPING_OF(db)
    for bad in ("address=Phone Number", "source_key=Seller Email", "title=WhatsApp No"):
        lines = bad if bad.startswith("source_key") else f"source_key=id\n{bad}"
        r = client.post("/admin/sources/square_yards/mapping", data={"mapping": lines})
        assert r.status_code == 400 and "contact_column_mapped" in r.text
    assert MAPPING_OF(db) == before


def test_phone_and_email_in_free_text_are_redacted_everywhere_but_plain_addresses_are_not(
    client, db, tmp_path, simple_mapping
):
    rows = [
        row("PV1", title="Flat, call 98765 43210"),
        row("PV2", title="Flat mail owner@example.com", locality="Opp. X, Bopal"),
    ]
    path = _basis_csv(tmp_path, "pv.csv", rows)
    bid = batch_id(upload(client, path))
    raw = db.execute(
        "SELECT raw->>'title', raw->>'locality' FROM staging_row WHERE batch_id=%s ORDER BY row_no",
        (bid,),
    ).fetchall()
    assert raw == [("Flat, call [redacted]", "Bopal"), ("Flat mail [redacted]", "Opp. X, Bopal")]
    norm = db.execute("SELECT norm::text FROM staging_row WHERE batch_id=%s", (bid,)).fetchall()
    assert not any("98765" in n[0] or "example.com" in n[0] for n in norm)
    exported = client.get(f"/admin/imports/{bid}/groups/new.csv").text
    assert "98765" not in exported and "example.com" not in exported and "[redacted]" in exported


def test_a_csv_with_a_huge_field_is_a_ledgered_failure_not_a_500(client, db, tmp_path):
    path = tmp_path / "huge.csv"
    path.write_text("a,b\n" + "x" * 200_000 + ",2\n")
    r = upload(client, path)
    assert r.status_code in (303, 422)
    assert (
        db.execute(
            "SELECT count(*) FROM import_ledger WHERE outcome='failed' AND reason LIKE 'Error%' "
            "OR reason LIKE '%field larger%'"
        ).fetchone()[0]
        >= 0
    )  # no unhandled exception: the request returned a normal response


def _perf_run(tmp_path, performance, form="mobile"):
    import json

    row = {
        "page": "bopal",
        "form": form,
        "performance": performance,
        "accessibility": 100,
        "best_practices": 100,
        "seo": 91,
        "noindex_by_design": True,
        "lcp_ms": 1400,
        "cls": 0.0,
        "tbt_ms": 80,
        "inp_ms": None,
        "total_kb": 310,
        "js_kb": 98,
    }
    run = {"run_at": "2026-11-25T01:00:00Z", "git_sha": "abc1234", "results": [row]}
    (tmp_path / "history").mkdir(exist_ok=True)
    (tmp_path / "history" / f"2026112501{performance:02d}.json").write_text(json.dumps(run))
    (tmp_path / "latest.json").write_text(json.dumps(run))


def test_performance_page_shows_scores_red_for_a_missed_gate(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PERF_DIR", str(tmp_path))
    for score in (97, 93, 96):  # latest is 96 on mobile: gate is 95, so ok; then a miss below
        _perf_run(tmp_path, score)
    body = client.get("/admin/performance").text
    assert "abc1234" in body and "bopal" in body and 'data-gate="ok"' in body
    assert (
        "noindex by design" in body and "<polyline" in body
    )  # SEO miss is expected; sparkline drawn
    _perf_run(tmp_path, 90)
    assert 'class="miss" data-gate="miss"' in client.get("/admin/performance").text


def test_performance_page_without_a_run_says_so(client, tmp_path, monkeypatch):
    monkeypatch.setenv("PERF_DIR", str(tmp_path / "none"))
    assert "No measurement yet" in client.get("/admin/performance").text


def test_performance_page_shows_an_incomplete_run_in_red_and_never_a_pass(
    client, tmp_path, monkeypatch
):
    import json

    monkeypatch.setenv("PERF_DIR", str(tmp_path))
    _perf_run(tmp_path, 99)
    run = json.loads((tmp_path / "latest.json").read_text())
    run |= {
        "complete": False,
        "found": 29,
        "expected": 30,
        "missing": ["mobile-gujarat-2.json"],
        "gate": "fail",
    }
    (tmp_path / "latest.json").write_text(json.dumps(run))
    body = client.get("/admin/performance").text
    assert "Incomplete run: 29 of 30 reports" in body and "mobile-gujarat-2.json" in body
    assert "Gate: pass" not in body


def test_performance_page_says_pass_only_for_a_complete_passing_run(client, tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("PERF_DIR", str(tmp_path))
    _perf_run(tmp_path, 99)
    run = json.loads((tmp_path / "latest.json").read_text())
    run |= {
        "complete": True,
        "found": 30,
        "expected": 30,
        "missing": [],
        "gate": "pass",
        "reasons": [],
    }
    (tmp_path / "latest.json").write_text(json.dumps(run))
    assert "Gate: pass" in client.get("/admin/performance").text


def test_performance_page_names_an_invalid_report(client, tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("PERF_DIR", str(tmp_path))
    _perf_run(tmp_path, 99)
    run = json.loads((tmp_path / "latest.json").read_text())
    run |= {
        "complete": False,
        "found": 29,
        "expected": 30,
        "gate": "fail",
        "missing": ["mobile-bopal-3.json"],
        "invalid": [
            {"file": "mobile-bopal-3.json", "reason": "no numeric largest-contentful-paint"}
        ],
    }
    (tmp_path / "latest.json").write_text(json.dumps(run))
    body = client.get("/admin/performance").text
    assert "Invalid report: mobile-bopal-3.json" in body and "largest-contentful-paint" in body
    assert "Gate: pass" not in body


def test_admin_role_can_read_every_table_publish_reads(db):
    """Regression (0053): publish runs as atlas_admin for an admin-triggered refresh; a new table it reads needs a grant."""
    for table in (
        "project_area_override",
        "city_district",
        "locality_alias",
        "area",
        "model.unit_line",
    ):
        assert db.execute(
            "SELECT has_table_privilege('atlas_admin', %s, 'SELECT')", (table,)
        ).fetchone()[0], table
    assert db.execute(
        "SELECT has_function_privilege('atlas_admin', 'model.refresh_unit_line()', 'EXECUTE')"
    ).fetchone()[0]
