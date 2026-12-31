"""Data contract (docs/platform/DATA_CONTRACT.md): flags, provenance, indexes, idempotence."""

import csv
import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from atlas_platform import gujrera, importer, locality, series
from atlas_platform.importer import ImportFailed
from atlas_platform.normalise import area_to_sqft
from tests.conftest import OBSERVED
from tests.test_guard import COLS, MAPPING, add_source, row, write
from tests.test_gujrera import prow, write_rows

SEEDS = Path(__file__).parents[1] / "seeds"
D1 = date(2026, 11, 24)


def test_hectare_factor():
    assert area_to_sqft(Decimal(1), "Hectare") == Decimal(107639)


@pytest.fixture
def src(pg):
    add_source(pg, "c_sy", "square_yards")
    return pg


def stage_rows(conn, tmp_path, rows, mapping=None, cols=None):
    path = write(tmp_path, rows, cols=cols or COLS)
    rep = importer.stage(conn, path, "c_sy", mapping or MAPPING, D1, "t", **OBSERVED)
    importer.commit(conn, rep.batch_id)
    return conn.execute(
        "SELECT o.fields FROM observation o JOIN entity e ON e.id=o.entity_id "
        "WHERE e.source_id='c_sy' ORDER BY e.id"
    ).fetchall()


def test_price_flags_missing_vs_source_zero(src, tmp_path):
    rows = [row("P1", price=""), row("P2", price="0"), row("P3", price="Price on request")]
    got = [f[0]["price_quality"] for f in stage_rows(src, tmp_path, rows)]
    assert got == ["missing", "source_zero", "missing"]
    fields = stage_rows(src, tmp_path, [row("P4", price="75 L")])
    assert fields[-1][0]["price_quality"] == "ok"
    assert fields[-1][0]["price"] == "7500000"


def test_area_unit_conversion_basis_and_provenance(src, tmp_path):
    cols = [*COLS, "unit", "basis", "orig"]
    mapping = dict(MAPPING, area_unit="unit", area_basis="basis", area_unit_src="orig")
    rows = [
        row("A1", area="100", unit="Sq.Yd.", basis="carpet", orig="Sq.Yd."),
        row("A2", area="1", unit="Hectare", basis="", orig="Hectare"),
    ]
    rows = [{**r} for r in rows]
    fields = [f[0] for f in stage_rows(src, tmp_path, rows, mapping, cols)]
    assert fields[0]["area"] == "900" and fields[0]["area_basis"] == "carpet"
    assert fields[0]["area_unit_src"] == "Sq.Yd."
    assert fields[1]["area"] == "107639" and fields[1]["area_basis"] == "unknown"


def test_unknown_area_unit_keeps_raw_without_converting(src, tmp_path):
    cols = [*COLS, "unit"]
    mapping = dict(MAPPING, area_unit="unit")
    f = stage_rows(src, tmp_path, [row("U1", area="55", unit="Furlong")], mapping, cols)[0][0]
    assert f["area"] is None
    assert f["area_raw"] == "55" and f["area_quality"] == "unknown_unit"


def test_gujrera_area_fields(pg, tmp_path):
    series.load_sources(pg, SEEDS / "sources.yaml")
    gujrera.import_gujrera(pg, write_rows(tmp_path, [prow(1, "1", "2", area_lo="19.51")]), D1)
    f = pg.execute("SELECT fields FROM observation").fetchone()[0]
    assert (f["area_unit"], f["area_unit_src"], f["area_basis"]) == (
        "sqm_inferred",
        "sqm",
        "unknown",
    )


def test_required_indexes_exist(pg):
    idx = {r[0]: r[1] for r in pg.execute("SELECT indexname, indexdef FROM pg_indexes")}
    defs = " ".join(idx.values())
    assert "ON public.entity USING btree (source_id, source_key)" in defs
    assert "ON public.series_point USING btree (area_id, period)" in defs


def test_provenance_parser_version_on_every_ledger_row(pg, tmp_path):
    series.load_sources(pg, SEEDS / "sources.yaml")
    add_source(pg, "c_sy", "square_yards")
    series.import_series(
        pg,
        SEEDS / "data" / "nhb_residex_assessment_hpi_annexure3_fy25.csv",
        "nhb_residex",
        "lender_valuation_index",
        "NHB-AR-2024-25",
    )
    gujrera.import_gujrera(pg, write_rows(tmp_path, [prow(1, "1", "2")]), D1)
    stage_rows(pg, tmp_path, [row("Z1")])
    with pytest.raises(ImportFailed):
        importer.stage(pg, tmp_path / "missing.csv", "c_sy", MAPPING, D1, "t", **OBSERVED)
    versions = pg.execute(
        "SELECT DISTINCT parser_version FROM import_ledger WHERE source_id IN "
        "('nhb_residex','gujrera','c_sy')"
    ).fetchall()
    assert versions == [(importer.PARSER_VERSION,)]


def snapshot(conn) -> dict:
    """Content fingerprint of every data table an importer may write (ledger rows excluded)."""
    out = {}
    queries = {
        "entity": "SELECT source_id, source_key, first_seen, last_seen, area_id FROM entity",
        "observation": "SELECT entity_id, as_of, fields::text FROM observation",
        "seen": "SELECT observation_id, seen_on FROM observation_seen",
        "link": "SELECT entity_a, entity_b FROM entity_link",
        "series": "SELECT source_id, area_id, period, base, value, provisional FROM series_point",
        "area": "SELECT level, name, parent_id FROM area",
        "alias": "SELECT alias, area_id, source_id FROM area_alias",
        "localias": "SELECT city_area_id, alias_spaced, area_id FROM locality_alias",
        "sources": "SELECT id, routes::text, enabled FROM source_registry",
    }
    for name, sql in queries.items():
        rows = sorted(map(repr, conn.execute(sql).fetchall()))
        out[name] = hashlib.sha256("\n".join(rows).encode()).hexdigest()
    return out


def test_every_importer_is_idempotent(pg, tmp_path):
    series_files = [
        (
            "nhb_residex",
            "lender_valuation_index",
            "NHB-AR-2024-25",
            "nhb_residex_assessment_hpi_annexure3_fy25.csv",
        ),
        ("rbi_hpi", "registered_txn_index", "2022-23", "rbi_hpi_18cities_base2022_23.csv"),
        ("rbi_hpi", "registered_txn_index", None, "rbi_hpi_ahmedabad_all_bases.csv"),
    ]
    listing = write(tmp_path, [row("I1"), row("I2", "9000000")], "l.csv")
    fixture = Path(__file__).parent / "fixtures" / "gujrera_head.csv"

    def run_all():
        series.load_sources(pg, SEEDS / "sources.yaml")
        locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
        for sid, measure, base, name in series_files:
            series.import_series(pg, SEEDS / "data" / name, sid, measure, base)
        gujrera.import_gujrera(pg, fixture, D1)
        rep = importer.stage(pg, listing, "square_yards", MAPPING, D1, "t", **OBSERVED)
        if rep.blocked_reason is None:
            importer.commit(pg, rep.batch_id)

    run_all()
    first = snapshot(pg)
    assert first["series"] and first["entity"]
    run_all()
    assert snapshot(pg) == first


def test_commit_failure_is_atomic_and_resumable(src, tmp_path):
    path = write(tmp_path, [row("R1"), row("R2"), row("R3")])
    rep = importer.stage(src, path, "c_sy", MAPPING, D1, "t", **OBSERVED)
    # a concurrent writer takes R3 between stage and commit
    src.execute("INSERT INTO entity(source_id, source_key) VALUES ('c_sy','R3')")
    with pytest.raises(ImportFailed):
        importer.commit(src, rep.batch_id)
    assert src.execute("SELECT count(*) FROM observation").fetchone() == (0,)
    assert src.execute(
        "SELECT count(*) FROM entity WHERE source_key IN ('R1','R2')"
    ).fetchone() == (0,)
    assert src.execute(
        "SELECT outcome FROM import_ledger WHERE batch_id=%s", (rep.batch_id,)
    ).fetchone() == ("failed",)
    # resume: stage the same file again; it is not blocked (nothing committed) and completes
    again = importer.stage(src, path, "c_sy", MAPPING, D1, "t", **OBSERVED)
    assert again.blocked_reason is None
    done = importer.commit(src, again.batch_id)
    assert src.execute("SELECT count(*) FROM entity WHERE source_id='c_sy'").fetchone() == (3,)
    assert done.versioned == 1 and done.to_insert == 2
    assert csv and psycopg  # imports used above


def test_stage_requires_a_stated_date_basis(pg, tmp_path):
    import inspect
    from datetime import date

    params = inspect.signature(importer.stage).parameters
    assert params["date_basis"].default is inspect.Parameter.empty  # no default anywhere
    assert params["acquired_at"].default is inspect.Parameter.empty
    path = write(tmp_path, [row("PB1")])
    with pytest.raises(TypeError):
        importer.stage(pg, path, "c_sy", MAPPING, D1, "t")
    with pytest.raises(ValueError, match="date_basis"):
        importer.stage(
            pg, path, "c_sy", MAPPING, D1, "t", date_basis="guess", acquired_at=date(2026, 11, 24)
        )


def test_source_observed_without_evidence_is_refused_and_ledgered_without_a_date_claim(
    pg, tmp_path
):
    from datetime import date

    add_source(pg, "c_sy")
    path = write(tmp_path, [row("PB2")])
    with pytest.raises(ImportFailed, match="evidence"):
        importer.stage(
            pg,
            path,
            "c_sy",
            MAPPING,
            D1,
            "t",
            date_basis="source_observed",
            acquired_at=date(2026, 11, 24),
        )
    basis = pg.execute(
        "SELECT date_basis, outcome FROM import_ledger WHERE source_id='c_sy' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert basis == ("acquired_only", "failed")


def test_ledger_has_no_default_date_basis(pg):
    with pytest.raises(psycopg.errors.NotNullViolation), pg.transaction():
        pg.execute("INSERT INTO import_ledger(outcome) VALUES ('committed')")
    with pytest.raises(psycopg.errors.CheckViolation), pg.transaction():
        pg.execute(
            "INSERT INTO import_ledger(outcome, date_basis) VALUES ('committed','source_observed')"
        )


def test_a_future_collection_date_is_refused_at_the_importer_and_ledgered(pg, tmp_path):
    from datetime import timedelta

    add_source(pg, "c_sy")
    path = write(tmp_path, [row("FD1")])
    today = importer.today_ist()
    obs = {"date_basis": "source_observed", "acquired_at": today, "evidence_note": "footer"}
    with pytest.raises(ImportFailed, match="future_source_date"):
        importer.stage(pg, path, "c_sy", MAPPING, today + timedelta(days=1), "t", **obs)
    reason = pg.execute(
        "SELECT outcome, reason FROM import_ledger WHERE source_id='c_sy' "
        "ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert reason == ("failed", "future_source_date")
    rep = importer.stage(pg, path, "c_sy", MAPPING, today, "t", **obs)  # today is accepted
    assert rep.blocked_reason is None and rep.to_insert == 1


def test_db_refuses_a_future_collection_date(pg):
    from datetime import timedelta

    today = importer.today_ist()
    sql = (
        "INSERT INTO import_ledger(outcome, date_basis, evidence_note, as_of, acquired_at) "
        "VALUES ('committed','source_observed','footer',%s,%s)"
    )
    with pytest.raises(psycopg.errors.CheckViolation), pg.transaction():
        pg.execute(sql, (today + timedelta(days=1), today))
    pg.execute(sql, (today, today))  # same IST day is fine
    # an undated file is judged by acquisition only, so a stored as_of equal to it is fine
    pg.execute(
        "INSERT INTO import_ledger(outcome, date_basis, as_of, acquired_at) "
        "VALUES ('committed','acquired_only',%s,%s)",
        (today, today),
    )


@pytest.mark.parametrize(
    "column",
    [
        "Phone Number",
        "Mobile_No",
        "E-mail",
        "contact",
        "Seller Name",
        "WhatsApp",
        "Owner_Name",
        "PAN",
        "pan_number",
        "PanCard",
        "Seller Email",
    ],
)
def test_contact_like_source_columns_are_flagged(column):
    from atlas_platform import guard

    assert guard.is_contact_column(column)


@pytest.mark.parametrize(
    "column",
    [
        "Address",
        "Locality",
        "Opp. Address",
        "expansion_area",
        "Panchmahal",
        "company_name",
        "Title",
    ],
)
def test_ordinary_source_columns_are_not_flagged(column):
    from atlas_platform import guard

    assert not guard.is_contact_column(column)


def test_stage_refuses_a_contact_column_before_reading_and_ledgers_it(pg, tmp_path):
    add_source(pg, "c_sy")
    path = tmp_path / "f.csv"
    path.write_text("id,Seller Email,price\nK1,a@b.com,100\n")
    with pytest.raises(ImportFailed, match="contact_column_mapped"):
        importer.stage(
            pg,
            path,
            "c_sy",
            {"source_key": "id", "address": "Seller Email", "price": "price"},
            D1,
            "t",
            **OBSERVED,
        )
    ledger = pg.execute(
        "SELECT outcome, reason FROM import_ledger WHERE source_id='c_sy' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert ledger == ("failed", "contact_column_mapped")
    assert pg.execute("SELECT count(*) FROM staging_row").fetchone()[0] == 0


def test_free_text_redaction_keeps_plain_addresses_and_numbers():
    from atlas_platform import guard

    assert guard.redact("call 98765 43210") == "call [redacted]"
    assert guard.redact("+91 98765-43210 or 09876543210 or 9876543210") == (
        "[redacted] or [redacted] or [redacted]"
    )
    assert guard.redact("mail a.b+c@x-y.co.in now") == "mail [redacted] now"
    assert guard.redact("Opp. X, Bopal") == "Opp. X, Bopal"
    assert guard.redact("PIN 380058, plot 12/3") == "PIN 380058, plot 12/3"
    row_ = guard.redact_row(
        {"t": "call 9876543210", "price": "9876543210"}, {"title": "t", "price": "price"}
    )
    assert row_ == {"t": "call [redacted]", "price": "9876543210"}  # numeric fields untouched


@pytest.mark.parametrize(
    ("identifier", "accepted"),
    [
        ("person@example.com", False),
        ("9876543210", False),
        ("+91 98765 43210", False),
        ("SY_GJ_99BD70EF21", True),
        ("12345", True),
    ],
)
def test_an_identifier_that_is_a_contact_rejects_the_whole_batch(
    pg, tmp_path, identifier, accepted
):
    add_source(pg, "c_sy")
    path = tmp_path / "f.csv"
    path.write_text(f"id,price,area\nOK1,100,10\n{identifier},100,10\n")
    mapping = {"source_key": "id", "price": "price", "area": "area"}
    before = pg.execute("SELECT count(*) FROM staging_row").fetchone()[0]
    if accepted:
        rep = importer.stage(pg, path, "c_sy", mapping, D1, "t", **OBSERVED)
        assert rep.rows_in == 2
        return
    with pytest.raises(ImportFailed, match=r"contact_in_identifier:2"):
        importer.stage(pg, path, "c_sy", mapping, D1, "t", **OBSERVED)
    assert pg.execute("SELECT count(*) FROM staging_row").fetchone()[0] == before
    assert pg.execute("SELECT count(*) FROM entity WHERE source_id='c_sy'").fetchone()[0] == 0
    reason = pg.execute(
        "SELECT outcome, reason FROM import_ledger WHERE source_id='c_sy' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert reason == ("failed", "contact_in_identifier:2")
