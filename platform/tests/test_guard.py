import csv
import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from atlas_platform import importer
from atlas_platform.importer import ImportFailed
from tests.conftest import OBSERVED

FIXTURES = Path(__file__).parent / "fixtures"
COLS = [
    "property_id",
    "title",
    "price_inr",
    "area_sqft",
    "property_type",
    "bedrooms",
    "locality",
    "city",
    "latitude",
    "longitude",
]
MAPPING = {
    "source_key": "property_id",
    "title": "title",
    "price": "price_inr",
    "area": "area_sqft",
    "ptype": "property_type",
    "bhk": "bedrooms",
    "locality": "locality",
    "city": "city",
    "lat": "latitude",
    "lon": "longitude",
}
D1, D2, D3 = date(2026, 11, 1), date(2026, 11, 20), date(2026, 12, 1)


def row(pid="A1", price="8000000", area="1000", **kw):
    base = {
        "property_id": pid,
        "title": f"3 BHK Flat {pid}",
        "price_inr": price,
        "area_sqft": area,
        "property_type": "Residential",
        "bedrooms": "3",
        "locality": "Bopal",
        "city": "Ahmedabad",
        "latitude": "",
        "longitude": "",
    }
    base.update(kw)
    return base


def write(tmp_path, rows, name="f.csv", cols=COLS):
    path = tmp_path / name
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def add_source(conn, sid, family=None, measure="asking_price"):
    conn.execute(
        "INSERT INTO source_registry(id, origin_family, measure_type, allowed_area_levels) "
        "VALUES (%s, %s, %s, '{locality,city}') ON CONFLICT DO NOTHING",
        (sid, family or sid, measure),
    )


def run(conn, path, sid, as_of, commit=True):
    rep = importer.stage(conn, path, sid, MAPPING, as_of, "tester", **OBSERVED)
    if commit and rep.blocked_reason is None:
        return importer.commit(conn, rep.batch_id)
    return rep


@pytest.fixture
def src(pg):
    add_source(pg, "g_sy", "square_yards")
    add_source(pg, "g_mb", "magicbricks")
    return pg


def entity_count(conn, sid):
    return conn.execute("SELECT count(*) FROM entity WHERE source_id=%s", (sid,)).fetchone()[0]


def eid(conn, sid, key):
    return conn.execute(
        "SELECT id FROM entity WHERE source_id=%s AND source_key=%s", (sid, key)
    ).fetchone()[0]


def test_same_file_blocked_but_reobserved(src, tmp_path):
    path = write(tmp_path, [row("A1"), row("A2", "9000000"), row("A3", "7000000")])
    first = run(src, path, "g_sy", D1)
    assert first.to_insert == 3
    second = run(src, path, "g_sy", D3)
    assert second.blocked_reason == "same_file"
    assert second.to_insert == 0
    assert second.reobserved == 3
    lasts = src.execute("SELECT DISTINCT last_seen FROM entity WHERE source_id='g_sy'").fetchall()
    assert lasts == [(D3,)]
    assert entity_count(src, "g_sy") == 3
    assert src.execute("SELECT count(*) FROM observation").fetchone()[0] == 3
    # every attempt is in the ledger, the blocked one included
    outcomes = src.execute(
        "SELECT outcome FROM import_ledger WHERE source_id='g_sy' ORDER BY created_at, outcome"
    ).fetchall()
    assert sorted(o[0] for o in outcomes) == ["blocked", "committed"]


def test_same_file_same_date_reobserves_nothing(src, tmp_path):
    path = write(tmp_path, [row("A1")])
    run(src, path, "g_sy", D1)
    again = run(src, path, "g_sy", D1)
    assert again.blocked_reason == "same_file"
    assert again.reobserved == 0


def test_in_file_exact_dupes_collapsed(src, tmp_path):
    path = write(tmp_path, [row("A1"), row("A1"), row("A2")])
    rep = run(src, path, "g_sy", D1)
    assert (rep.rows_in, rep.exact_dupes, rep.to_insert) == (3, 1, 2)
    assert entity_count(src, "g_sy") == 2


def test_unchanged_entity_is_idempotent(src, tmp_path):
    run(src, write(tmp_path, [row("A1")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("A1"), row("A9")], "b.csv"), "g_sy", D2)
    assert (rep.already_present, rep.versioned, rep.to_insert) == (1, 0, 1)
    assert src.execute(
        "SELECT count(*) FROM observation WHERE entity_id=%s", (eid(src, "g_sy", "A1"),)
    ).fetchone() == (1,)
    # an unchanged entity seen again on a later date is re-observed
    assert src.execute(
        "SELECT last_seen FROM entity WHERE id=%s", (eid(src, "g_sy", "A1"),)
    ).fetchone() == (D2,)
    assert rep.reobserved == 1


def test_price_drop_creates_version(src, tmp_path):
    run(src, write(tmp_path, [row("X", "8000000")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("X", "7500000")], "b.csv"), "g_sy", D2)
    assert rep.versioned == 1
    assert entity_count(src, "g_sy") == 1
    assert importer.price_history(src, eid(src, "g_sy", "X")) == [
        Decimal(8000000),
        Decimal(7500000),
    ]


def test_contradiction_held(src, tmp_path):
    run(src, write(tmp_path, [row("X", "8000000")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("X", "7500000")], "b.csv"), "g_sy", D1)
    assert rep.held == 1
    assert importer.price_history(src, eid(src, "g_sy", "X")) == [Decimal(8000000)]


def test_type_change_held(src, tmp_path):
    run(src, write(tmp_path, [row("X")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("X", property_type="Plot")], "b.csv"), "g_sy", D2)
    assert rep.held == 1
    assert rep.versioned == 0


def test_in_file_conflicting_rows_held(src, tmp_path):
    rep = run(src, write(tmp_path, [row("X", "8000000"), row("X", "9000000")]), "g_sy", D1)
    assert (rep.to_insert, rep.held) == (1, 1)


def drive_rows(platform):
    with (FIXTURES / "drive_sample_head.csv").open(newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["source_platform"] == platform]


def test_artefact_cluster_quarantined(src, tmp_path):
    rows = drive_rows("SquareYards")
    path = write(tmp_path, rows, cols=list(rows[0].keys()))
    rep = run(src, path, "g_sy", D1)
    assert rep.quarantined == 111
    assert rep.rows_in == len(rows)
    assert rep.to_insert == len(rows) - 111 - rep.exact_dupes - rep.held
    # quarantined rows never reach the live tables
    villas = src.execute(
        "SELECT count(*) FROM observation WHERE fields->>'title' LIKE '5 BHK Villa for Sale in Jahangirpura%'"
    ).fetchone()[0]
    assert villas == 0


def test_small_repeat_is_not_a_cluster(src, tmp_path):
    rows = [
        row(f"C{i}", "5000000", area=str(900 + i), latitude="23.0", longitude="72.5", title="Same")
        for i in range(9)
    ]
    rep = run(src, write(tmp_path, rows), "g_sy", D1)
    assert rep.quarantined == 0
    assert rep.to_insert == 9


def test_cross_source_link(src, tmp_path):
    run(src, write(tmp_path, [row("S1", "8000000", "1000")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("M1", "8100000", "1020")], "b.csv"), "g_mb", D1)
    assert rep.linked == 1
    assert importer.supply_count(src) == 1
    assert entity_count(src, "g_sy") + entity_count(src, "g_mb") == 2
    assert src.execute("SELECT count(*) FROM observation").fetchone()[0] == 2


def test_cross_source_far_apart_not_linked(src, tmp_path):
    run(src, write(tmp_path, [row("S1", "8000000", "1000")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("M1", "9000000", "1000")], "b.csv"), "g_mb", D1)
    assert rep.linked == 0
    assert importer.supply_count(src) == 2


def test_missing_entity_is_unknown(src, tmp_path):
    run(src, write(tmp_path, [row("A1"), row("A2")], "a.csv"), "g_sy", D1)
    run(src, write(tmp_path, [row("A1")], "b.csv"), "g_sy", D2)
    last = src.execute(
        "SELECT last_seen FROM entity WHERE id=%s", (eid(src, "g_sy", "A2"),)
    ).fetchone()
    assert last == (D1,)


def test_fallback_key_when_no_listing_id(src, tmp_path):
    rows = [row("", "8000000"), row("", "8000000")]
    rows[1]["title"] = rows[0]["title"]
    rep = run(src, write(tmp_path, rows), "g_sy", D1)
    assert (rep.exact_dupes, rep.to_insert) == (1, 1)
    key = src.execute("SELECT source_key FROM entity WHERE source_id='g_sy'").fetchone()[0]
    assert len(key) == 64 and int(key, 16) >= 0


def test_stage_does_not_touch_live_tables(src, tmp_path):
    importer.stage(src, write(tmp_path, [row("A1")]), "g_sy", MAPPING, D1, "tester", **OBSERVED)
    assert entity_count(src, "g_sy") == 0
    assert src.execute("SELECT count(*) FROM staging_row").fetchone()[0] >= 1


def test_every_attempt_ledgered(src, tmp_path):
    path = write(tmp_path, [row("A1")])
    bad = dict(MAPPING, price="no_such_column")
    with pytest.raises(ImportFailed):
        importer.stage(src, path, "g_sy", bad, D1, "tester", **OBSERVED)
    got = src.execute("SELECT outcome, reason FROM import_ledger WHERE source_id='g_sy'").fetchall()
    assert len(got) == 1 and got[0][0] == "failed" and "no_such_column" in got[0][1]


def test_failed_attempt_for_missing_file_is_ledgered(src, tmp_path):
    with pytest.raises(ImportFailed):
        importer.stage(src, tmp_path / "nope.csv", "g_sy", MAPPING, D1, "tester", **OBSERVED)
    assert src.execute("SELECT outcome FROM import_ledger WHERE source_id='g_sy'").fetchall() == [
        ("failed",)
    ]


def test_commit_twice_is_refused(src, tmp_path):
    rep = run(src, write(tmp_path, [row("A1")]), "g_sy", D1)
    with pytest.raises(ImportFailed):
        importer.commit(src, rep.batch_id)


def test_ledger_row_carries_counts_and_hash(src, tmp_path):
    path = write(tmp_path, [row("A1"), row("A1"), row("A2")])
    rep = run(src, path, "g_sy", D1)
    sha, rows_in, inserted, skipped, outcome = src.execute(
        "SELECT file_sha256, rows_in, inserted, skipped, outcome FROM import_ledger "
        "WHERE batch_id=%s",
        (rep.batch_id,),
    ).fetchone()
    assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
    assert (rows_in, inserted, skipped, outcome) == (3, 2, 1, "committed")


def test_rollback_erases_contacts_first_and_removes_batch(src, tmp_path):
    rep = run(src, write(tmp_path, [row("A1"), row("A2")]), "g_sy", D1)
    e1 = eid(src, "g_sy", "A1")
    src.execute(
        "SELECT pii.put_contact(%s, 'g_sy', 'phone', '+91 98765 43210', 'dedupe', %s)", (e1, D1)
    )
    importer.rollback(src, rep.batch_id)
    assert entity_count(src, "g_sy") == 0
    assert src.execute("SELECT count(*) FROM pii.contact WHERE entity_id=%s", (e1,)).fetchone() == (
        0,
    )
    assert src.execute(
        "SELECT count(*) FROM pii.erasure_receipt WHERE entity_id=%s AND reason='rollback'", (e1,)
    ).fetchone() == (1,)
    assert src.execute(
        "SELECT outcome FROM import_ledger WHERE batch_id=%s", (rep.batch_id,)
    ).fetchone() == ("rolled_back",)


def test_rollback_keeps_earlier_entities_and_restores_last_seen(src, tmp_path):
    run(src, write(tmp_path, [row("X", "8000000")], "a.csv"), "g_sy", D1)
    rep = run(src, write(tmp_path, [row("X", "7500000"), row("Y")], "b.csv"), "g_sy", D2)
    importer.rollback(src, rep.batch_id)
    x = eid(src, "g_sy", "X")
    assert importer.price_history(src, x) == [Decimal(8000000)]
    assert src.execute("SELECT last_seen FROM entity WHERE id=%s", (x,)).fetchone() == (D1,)
    assert entity_count(src, "g_sy") == 1


def test_rollback_then_reimport_same_file(src, tmp_path):
    path = write(tmp_path, [row("A1")])
    rep = run(src, path, "g_sy", D1)
    importer.rollback(src, rep.batch_id)
    again = run(src, path, "g_sy", D1)
    assert again.blocked_reason is None and again.to_insert == 1


def test_contact_columns_cannot_be_mapped(src, tmp_path):
    bad = dict(MAPPING, contact_phone="property_id")
    with pytest.raises(ImportFailed):
        importer.stage(src, write(tmp_path, [row("A1")]), "g_sy", bad, D1, "tester", **OBSERVED)
    reason = src.execute("SELECT reason FROM import_ledger WHERE source_id='g_sy'").fetchone()[0]
    assert "pii" in reason


def test_staging_never_holds_unmapped_columns(src, tmp_path):
    rows = [row("A1")]
    rows[0]["seller_name"] = "Secret Seller"
    path = write(tmp_path, rows, cols=COLS + ["seller_name"])
    rep = importer.stage(src, path, "g_sy", MAPPING, D1, "tester", **OBSERVED)
    dump = src.execute(
        "SELECT raw::text FROM staging_row WHERE batch_id=%s", (rep.batch_id,)
    ).fetchone()[0]
    assert "Secret" not in dump


def test_oversize_file_is_blocked_and_ledgered(src, tmp_path, monkeypatch):
    path = write(tmp_path, [row(f"B{i}") for i in range(20)])
    size = path.stat().st_size
    monkeypatch.setattr(importer, "MAX_IMPORT_BYTES", size - 1)
    rep = importer.stage(src, path, "g_sy", MAPPING, D1, "tester", **OBSERVED)
    assert rep.blocked_reason == f"too_large: {size}/21"
    led = src.execute(
        "SELECT outcome, reason, file_sha256 FROM import_ledger WHERE batch_id=%s", (rep.batch_id,)
    ).fetchone()
    assert led[0] == "blocked" and led[1] == rep.blocked_reason
    assert led[2] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert src.execute("SELECT count(*) FROM staging_row").fetchone() == (0,)
    assert entity_count(src, "g_sy") == 0


def test_too_many_rows_is_blocked(src, tmp_path, monkeypatch):
    path = write(tmp_path, [row(f"B{i}") for i in range(20)])
    monkeypatch.setattr(importer, "MAX_IMPORT_ROWS", 10)
    rep = importer.stage(src, path, "g_sy", MAPPING, D1, "tester", **OBSERVED)
    assert rep.blocked_reason.startswith("too_large: ") and rep.blocked_reason.endswith("/21")
    assert src.execute("SELECT count(*) FROM staging_row").fetchone() == (0,)


def test_limits_default_and_env_configurable(monkeypatch):
    assert importer.MAX_IMPORT_BYTES == 20 * 1024 * 1024  # measured: ~14.4 MB RSS per MB input
    assert importer.MAX_IMPORT_ROWS == 60_000
    monkeypatch.setenv("ATLAS_MAX_IMPORT_BYTES", "1234")
    monkeypatch.setenv("ATLAS_MAX_IMPORT_ROWS", "56")
    assert importer.limits() == (1234, 56)


def test_file_at_the_limit_is_accepted(src, tmp_path, monkeypatch):
    path = write(tmp_path, [row("B1")])
    monkeypatch.setattr(importer, "MAX_IMPORT_BYTES", path.stat().st_size)
    assert (
        importer.stage(src, path, "g_sy", MAPPING, D1, "tester", **OBSERVED).blocked_reason is None
    )


def test_oversize_rejected_before_full_read(src, tmp_path, monkeypatch):
    path = write(tmp_path, [row(f"R{i}") for i in range(20)])
    monkeypatch.setattr(importer, "MAX_IMPORT_ROWS", 10)

    def _boom(*_a, **_k):
        raise AssertionError("_read must not run for an oversize file")

    monkeypatch.setattr(importer, "_read", _boom)
    rep = importer.stage(src, path, "g_sy", MAPPING, D1, "tester", **OBSERVED)
    assert rep.blocked_reason.startswith("too_large: ")
