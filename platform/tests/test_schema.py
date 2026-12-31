import uuid
from datetime import date, timedelta

import psycopg
import pytest

from atlas_platform import migrate
from tests.conftest import ns_role

ALICE, BOB, WEBPUB = ns_role("admin_alice"), ns_role("admin_bob"), ns_role("web_public")

CORE_TABLES = {
    ("public", "source_registry"),
    ("public", "import_ledger"),
    ("public", "staging_row"),
    ("public", "entity"),
    ("public", "observation"),
    ("public", "series_point"),
    ("public", "area"),
    ("public", "area_alias"),
    ("public", "locality_review"),
    ("pii", "contact"),
    ("pii", "access_log"),
    ("pii", "erasure_request"),
    ("pii", "erasure_receipt"),
}


@pytest.fixture(scope="module")
def schema(test_dsn):
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        migrate.apply(conn)
        for role in (ALICE, BOB, WEBPUB):
            conn.execute(f"DROP ROLE IF EXISTS {role}")
        conn.execute(f"CREATE ROLE {ALICE} LOGIN PASSWORD 'a' IN ROLE atlas_admin")
        conn.execute(f"CREATE ROLE {BOB} LOGIN PASSWORD 'b' IN ROLE atlas_admin")
        conn.execute(f"CREATE ROLE {WEBPUB} LOGIN PASSWORD 'p' IN ROLE atlas_public")
        conn.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
            "VALUES ('t_src','t_fam','asking_price','{locality}') ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
            "VALUES ('t_rbi','rbi','registered_txn_index','{country,city}') ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO area(level, name) VALUES ('country','India') ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO area(level, name, parent_id) SELECT 'state','Gujarat', id FROM area "
            "WHERE level='country' AND name='India' ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO area(level, name, parent_id) SELECT 'city','Ahmedabad', id FROM area "
            "WHERE level='state' AND name='Gujarat' ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO area(level, name, parent_id) SELECT 'locality','Bopal', id FROM area "
            "WHERE level='city' AND name='Ahmedabad' ON CONFLICT DO NOTHING"
        )
    _DSN["owner"] = test_dsn
    yield test_dsn
    # ERR-014: this module commits rows (autocommit) into the SHARED test database: entities with fixed ids (1, 77, ...) and four areas.
    # Left behind, a later test that takes id 1 from the sequence fails with a duplicate entity_pkey (test_schema before test_publish).
    # Remove everything this module created, children first; a row something else still references is left alone.
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        for sql in (
            "DELETE FROM pii.contact WHERE entity_id IN (SELECT id FROM entity WHERE source_id IN ('t_src','t_rbi'))",
            "DELETE FROM entity WHERE source_id IN ('t_src','t_rbi')",
            "DELETE FROM area WHERE level='locality' AND name='Bopal'",
            "DELETE FROM area WHERE level='city' AND name='Ahmedabad'",
            "DELETE FROM area WHERE level='state' AND name='Gujarat'",
            "DELETE FROM area WHERE level='country' AND name='India'",
            "DELETE FROM source_registry WHERE id IN ('t_src','t_rbi')",
        ):
            try:
                conn.execute(sql)
            except psycopg.errors.ForeignKeyViolation:
                pass


def _as(dsn: str, user: str, pwd: str) -> psycopg.Connection:
    base = dsn.split("@", 1)[1]
    conn = psycopg.connect(f"postgresql://{user}:{pwd}@{base}", autocommit=True)
    conn.execute("SELECT set_config('atlas.pii_key', %s, false)", ("test-key-0123456789",))
    return conn


_DSN = {}


def _ensure_entity(entity_id: int) -> None:
    with psycopg.connect(_DSN["owner"], autocommit=True) as owner:
        owner.execute(
            "INSERT INTO entity(id, source_id, source_key) VALUES (%s, 't_src', %s) "
            "ON CONFLICT DO NOTHING",
            (entity_id, f"k{entity_id}"),
        )


def _put(conn, value="9876543210", last_seen=None, entity_id=1):
    _ensure_entity(entity_id)
    return conn.execute(
        "SELECT pii.put_contact(%s, 't_src', 'phone', %s, 'dedupe', %s)",
        (entity_id, value, last_seen or date.today()),
    ).fetchone()[0]


def test_tables_exist(schema, db):
    rows = db.execute(
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_schema IN ('public','pii')"
    ).fetchall()
    assert CORE_TABLES <= set(rows)


def test_public_role_cannot_read_pii(schema):
    with (
        _as(schema, WEBPUB, "p") as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT 1 FROM pii.contact")


def test_direct_select_denied_even_for_admin(schema):
    with (
        _as(schema, ALICE, "a") as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT * FROM pii.contact")


def test_pii_value_is_encrypted(schema):
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500001")
    with psycopg.connect(schema) as owner:
        raw = owner.execute("SELECT value_enc FROM pii.contact WHERE id=%s", (cid,)).fetchone()[0]
    assert b"9876500001" not in bytes(raw)


def test_read_is_audited(schema):
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500002")
        value = conn.execute("SELECT pii.read_contact(%s, 'verify seller')", (cid,)).fetchone()[0]
        assert value == "9876500002"
        logs = conn.execute(
            "SELECT who, reason FROM pii.access_log_view WHERE contact_id=%s", (cid,)
        ).fetchall()
    assert logs == [(ALICE, "verify seller")]


def test_read_requires_reason(schema):
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500003")
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("SELECT pii.read_contact(%s, '  ')", (cid,))
        n = conn.execute(
            "SELECT count(*) FROM pii.access_log_view WHERE contact_id=%s", (cid,)
        ).fetchone()[0]
    assert n == 0


def test_actor_cannot_be_spoofed(schema):
    with _as(schema, BOB, "b") as conn:
        cid = _put(conn, "9876500004")
        conn.execute(f"SET application_name = '{ALICE}'")
        conn.execute(f"SELECT set_config('atlas.actor', '{ALICE}', false)")
        conn.execute("SELECT pii.read_contact(%s, 'check')", (cid,))
        who = conn.execute(
            "SELECT who FROM pii.access_log_view WHERE contact_id=%s", (cid,)
        ).fetchone()[0]
    assert who == BOB


def test_public_cannot_call_read_contact(schema):
    with (
        _as(schema, WEBPUB, "p") as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute("SELECT pii.read_contact(1, 'x')")


def test_purpose_and_retention_recorded(schema):
    seen = date(2026, 11, 1)
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500005", last_seen=seen)
    with psycopg.connect(schema) as owner:
        purpose, retain = owner.execute(
            "SELECT purpose, retain_until FROM pii.contact WHERE id=%s", (cid,)
        ).fetchone()
    assert purpose == "dedupe"
    assert retain == seen + timedelta(days=180)


def test_retention_purge(schema):
    old = date(2020, 1, 1)
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500006", last_seen=old, entity_id=77)
    with psycopg.connect(schema, autocommit=True) as owner:
        owner.execute("SELECT pii.purge_expired(%s)", (date(2026, 11, 24),))
        assert (
            owner.execute("SELECT count(*) FROM pii.contact WHERE id=%s", (cid,)).fetchone()[0] == 0
        )
        receipt = owner.execute(
            "SELECT reason FROM pii.erasure_receipt WHERE contact_id=%s", (cid,)
        ).fetchone()
    assert receipt == ("retention",)


def test_erasure_request_deadline(schema):
    ent = 9000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500007", entity_id=ent)
        rid = conn.execute(
            "SELECT pii.request_erasure(%s, 'data subject email')", (ent,)
        ).fetchone()[0]
        conn.execute("SELECT pii.process_erasures(now())")
    with psycopg.connect(schema) as owner:
        due, done = owner.execute(
            "SELECT due_by, done_at FROM pii.erasure_request WHERE id=%s", (rid,)
        ).fetchone()
        left = owner.execute(
            "SELECT count(*) FROM pii.contact WHERE entity_id=%s", (ent,)
        ).fetchone()[0]
        receipt = owner.execute(
            "SELECT reason FROM pii.erasure_receipt WHERE contact_id=%s", (cid,)
        ).fetchone()
        cols = [
            r[0]
            for r in owner.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='pii' AND table_name='erasure_receipt'"
            ).fetchall()
        ]
    assert done is not None and left == 0 and receipt == ("request",)
    assert (due - done).days >= 29
    assert not {"value_enc", "value"} & set(cols)


def test_overdue_erasure_alert(schema):
    ent = 8000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        rid = conn.execute("SELECT pii.request_erasure(%s, 'phone call')", (ent,)).fetchone()[0]
        later = conn.execute("SELECT now() + interval '31 days'").fetchone()[0]
        overdue = [
            r[0]
            for r in conn.execute("SELECT id FROM pii.overdue_erasures(%s)", (later,)).fetchall()
        ]
    assert rid in overdue


def _area(conn, level, name):
    return conn.execute("SELECT id FROM area WHERE level=%s AND name=%s", (level, name)).fetchone()[
        0
    ]


def _series(conn, measure, area_id):
    conn.execute(
        "INSERT INTO series_point(source_id, measure_type, area_id, source_label, period, value) "
        "VALUES ('t_rbi', %s, %s, 'x', 'Q1.2026-27', 118.83)",
        (measure, area_id),
    )


def test_source_must_declare_area_levels(schema, db):
    with pytest.raises(psycopg.errors.NotNullViolation):
        db.execute(
            "INSERT INTO source_registry(id, origin_family, measure_type) "
            "VALUES ('no_levels','f','asking_price')"
        )


def test_series_measure_mismatch_rejected(schema, db):
    with pytest.raises(psycopg.errors.RaiseException):
        _series(db, "asking_price", _area(db, "city", "Ahmedabad"))


def test_index_cannot_attach_to_locality(schema, db):
    with pytest.raises(psycopg.errors.RaiseException):
        _series(db, "registered_txn_index", _area(db, "locality", "Bopal"))


def test_valid_rbi_city_point_accepted(schema, db):
    _series(db, "registered_txn_index", _area(db, "city", "Ahmedabad"))
    n = db.execute("SELECT count(*) FROM series_point WHERE source_id='t_rbi'").fetchone()[0]
    assert n == 1


def test_repeat_observation_upserts(schema):
    ent = 7000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        first = _put(conn, "9876500010", last_seen=date(2026, 11, 1), entity_id=ent)
        again = _put(conn, "98765 00010", last_seen=date(2026, 12, 1), entity_id=ent)
    with psycopg.connect(schema) as owner:
        rows = owner.execute(
            "SELECT id, first_seen, last_seen, retain_until FROM pii.contact WHERE entity_id=%s",
            (ent,),
        ).fetchall()
    assert first == again and len(rows) == 1
    assert rows[0][1:] == (
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2026, 12, 1) + timedelta(days=180),
    )


def test_older_observation_does_not_shrink_retention(schema):
    ent = 6000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        _put(conn, "9876500011", last_seen=date(2026, 12, 1), entity_id=ent)
        _put(conn, "9876500011", last_seen=date(2026, 10, 1), entity_id=ent)
    with psycopg.connect(schema) as owner:
        rows = owner.execute(
            "SELECT last_seen FROM pii.contact WHERE entity_id=%s", (ent,)
        ).fetchall()
    assert rows == [(date(2026, 12, 1),)]


def test_entity_delete_blocked_while_contacts_exist(schema):
    ent = 5000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        _put(conn, "9876500012", entity_id=ent)
    with psycopg.connect(schema) as owner, pytest.raises(psycopg.errors.ForeignKeyViolation):
        owner.execute("DELETE FROM entity WHERE id=%s", (ent,))


def test_rollback_erasure_leaves_no_orphan(schema):
    ent = 4000 + uuid.uuid4().int % 1000
    with _as(schema, ALICE, "a") as conn:
        cid = _put(conn, "9876500013", entity_id=ent)
    with psycopg.connect(schema, autocommit=True) as owner:
        owner.execute("SELECT pii.erase_entity(%s, 'rollback')", (ent,))
        owner.execute("DELETE FROM entity WHERE id=%s", (ent,))
        left = owner.execute(
            "SELECT count(*) FROM pii.contact WHERE entity_id=%s", (ent,)
        ).fetchone()[0]
        receipt = owner.execute(
            "SELECT reason FROM pii.erasure_receipt WHERE contact_id=%s", (cid,)
        ).fetchone()
    assert left == 0 and receipt == ("rollback",)
