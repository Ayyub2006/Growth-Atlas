"""Raw landing layer (migration 0044): lossless, idempotent, admin-only, no contact columns (test-first)."""

import csv
import hashlib
import json
from pathlib import Path

import psycopg
import pytest

from atlas_platform import ingest
from tests.conftest import API_TEST_ROLE


def _drop(
    tmp_path: Path,
    rows,
    columns=("record_id", "title", "price_inr", "raw"),
    name="listings_x_latest_2026-11-26.csv",
    pii=(),
):
    p = tmp_path / name
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerows(rows)
    data = p.read_bytes()
    manifest = {
        "day": "2026-11-26",
        "mode": "full",
        "files": [
            {
                "name": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "rows": len(rows),
                "columns": [{"name": c} for c in columns],
                "row_grain": "one row per listing",
                "key_column": "record_id",
                "source_site": "example",
                "scraper_version": "t1",
                "collection_started_utc": "2026-11-25T21:00:00",
                "collection_finished_utc": "2026-11-25T22:00:00",
                "personal_data_columns": list(pii),
            }
        ],
    }
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest))
    return p


ROWS = [
    [
        "1",
        "3 BHK Flat for Sale in Bopal",
        "7500000",
        '{"area": "1,200 sqft", "link": "/x&id=ab12"}',
    ],
    ["2", 'Quote " and, comma', "", '{"k": "ગુજરાતી"}'],
    ["3", "line\nbreak", "100", "{}"],
]


def test_every_row_and_column_lands_verbatim(pg, tmp_path):
    _drop(tmp_path, ROWS)
    rep = ingest.load_drop(pg, tmp_path, operator="test")
    assert rep["loaded_files"] == 1 and rep["rows"] == 3
    got = pg.execute("SELECT row_number, data FROM raw.row ORDER BY row_number").fetchall()
    assert [r[0] for r in got] == [1, 2, 3]
    assert got[0][1] == {
        "record_id": "1",
        "title": ROWS[0][1],
        "price_inr": "7500000",
        "raw": ROWS[0][3],
    }
    assert got[1][1]["title"] == 'Quote " and, comma' and got[1][1]["price_inr"] == ""
    assert got[2][1]["title"] == "line\nbreak"
    batch = pg.execute(
        "SELECT file_name, rows_loaded, rows_declared, parser_version FROM raw.file_batch"
    ).fetchone()
    assert batch == ("listings_x_latest_2026-11-26.csv", 3, 3, "t1")


def test_a_redelivered_file_is_a_noop(pg, tmp_path):
    _drop(tmp_path, ROWS)
    ingest.load_drop(pg, tmp_path, operator="test")
    again = ingest.load_drop(pg, tmp_path, operator="test")
    assert again["loaded_files"] == 0 and again["skipped_files"] == 1
    assert pg.execute("SELECT count(*) FROM raw.row").fetchone()[0] == 3
    assert pg.execute("SELECT count(*) FROM raw.file_batch").fetchone()[0] == 1


def test_a_tampered_file_or_wrong_row_count_is_refused_and_nothing_lands(pg, tmp_path):
    p = _drop(tmp_path, ROWS)
    p.write_text(p.read_text(encoding="utf-8") + "9,extra,1,{}\n", encoding="utf-8")
    with pytest.raises(ingest.IngestRefused, match="sha256"):
        ingest.load_drop(pg, tmp_path, operator="test")
    assert pg.execute("SELECT count(*) FROM raw.file_batch").fetchone()[0] == 0


def test_a_contact_column_is_refused_and_nothing_lands(pg, tmp_path):
    _drop(tmp_path, ROWS, columns=("record_id", "title", "phone", "raw"))
    with pytest.raises(ingest.IngestRefused, match="contact"):
        ingest.load_drop(pg, tmp_path, operator="test")
    assert pg.execute("SELECT count(*) FROM raw.row").fetchone()[0] == 0


def test_a_manifest_that_declares_personal_data_is_refused(pg, tmp_path):
    _drop(tmp_path, ROWS, pii=("title",))
    with pytest.raises(ingest.IngestRefused, match="personal"):
        ingest.load_drop(pg, tmp_path, operator="test")


def test_raw_is_admin_only_the_public_role_sees_nothing(pg, tmp_path, public_login_dsn):
    _drop(tmp_path, ROWS)
    ingest.load_drop(pg, tmp_path, operator="test")
    pg.execute(f"SET LOCAL ROLE {API_TEST_ROLE}")
    try:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), pg.transaction():
            pg.execute("SELECT count(*) FROM raw.row")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), pg.transaction():
            pg.execute("SELECT count(*) FROM raw.file_batch")
    finally:
        pg.execute("RESET ROLE")
