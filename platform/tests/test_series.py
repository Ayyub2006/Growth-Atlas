from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from atlas_platform import importer, series
from atlas_platform.importer import ImportFailed

SEEDS = Path(__file__).parents[1] / "seeds"
NHB = SEEDS / "data" / "nhb_residex_assessment_hpi_annexure3_fy25.csv"
RBI18 = SEEDS / "data" / "rbi_hpi_18cities_base2022_23.csv"
RBI_AMD = SEEDS / "data" / "rbi_hpi_ahmedabad_all_bases.csv"
NHB_FY25 = "NHB-AR-2024-25"


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    return pg


def point(conn, source, label, period, base):
    row = conn.execute(
        "SELECT sp.value FROM series_point sp JOIN area_alias a ON a.area_id=sp.area_id "
        "WHERE sp.source_id=%s AND a.alias=%s AND (a.source_id=%s OR a.source_id IS NULL) "
        "AND sp.period=%s AND sp.base=%s",
        (source, label, source, period, base),
    ).fetchone()
    return row[0] if row else None


def count(conn, source):
    return conn.execute(
        "SELECT count(*) FROM series_point WHERE source_id=%s", (source,)
    ).fetchone()[0]


def test_load_sources_is_idempotent_and_complete(pg):
    first = series.load_sources(pg, SEEDS / "sources.yaml")
    assert series.load_sources(pg, SEEDS / "sources.yaml") == first
    ids = {r[0] for r in pg.execute("SELECT id FROM source_registry")}
    assert {"square_yards", "magicbricks", "nhb_residex", "rbi_hpi", "gujrera"} <= ids
    levels = pg.execute(
        "SELECT allowed_area_levels::text FROM source_registry WHERE id='rbi_hpi'"
    ).fetchone()[0]
    assert levels == "{country,city}"
    assert pg.execute("SELECT count(*) FROM area WHERE level='city'").fetchone()[0] >= 52


def test_nhb_loads_250_points(seeded):
    rep = series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    assert rep.to_insert == 250 and rep.held == 0
    assert count(seeded, "nhb_residex") == 250
    assert point(seeded, "nhb_residex", "Ahmedabad", "Mar-2025", NHB_FY25) == Decimal(215)


def test_rbi_18_city_loads_323_points(seeded):
    rep = series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    assert rep.to_insert == 323
    assert point(seeded, "rbi_hpi", "All India", "Q1.2026-27", "2022-23") == Decimal("117.49")
    prov = seeded.execute(
        "SELECT provisional FROM series_point WHERE period='Q1.2026-27' AND source_id='rbi_hpi' "
        "LIMIT 1"
    ).fetchone()
    assert prov == (True,)


def test_reload_inserts_nothing(seeded):
    series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    again = series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    assert (again.to_insert, again.already_present, again.held) == (0, 250, 0)
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    again = series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    assert (again.to_insert, again.already_present) == (0, 323)


def test_bases_are_stored_apart_and_never_spliced(seeded):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    bases = {
        r[0]
        for r in seeded.execute("SELECT DISTINCT base FROM series_point WHERE source_id='rbi_hpi'")
    }
    assert bases == {"2008-09", "2010-11", "2022-23"}
    two = seeded.execute(
        "SELECT period FROM series_point WHERE source_id='rbi_hpi' GROUP BY period "
        "HAVING count(DISTINCT base) > 1 LIMIT 1"
    ).fetchone()
    assert two is not None  # same period, two bases, two values: no splice
    # the 2022-23 base appears in both RBI files with identical values: no duplicates, no hold
    rep = series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    assert rep.held == 0


def test_measure_type_per_source(seeded):
    series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    got = dict(
        seeded.execute(
            "SELECT source_id, min(measure_type::text) FROM series_point GROUP BY 1"
        ).fetchall()
    )
    assert got["nhb_residex"] == "lender_valuation_index"
    assert got["rbi_hpi"] == "registered_txn_index"
    with pytest.raises(ImportFailed):
        series.import_series(seeded, NHB, "nhb_residex", "registered_txn_index", "x")


def test_scopes_distinct(seeded):
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    india = seeded.execute("SELECT id FROM area WHERE level='country' AND name='India'").fetchone()[
        0
    ]
    amd = seeded.execute("SELECT id FROM area WHERE level='city' AND name='Ahmedabad'").fetchone()[
        0
    ]
    gujarat = seeded.execute(
        "SELECT id FROM area WHERE level='state' AND name='Gujarat'"
    ).fetchone()[0]
    assert len({india, amd, gujarat}) == 3
    parent = seeded.execute("SELECT parent_id FROM area WHERE id=%s", (amd,)).fetchone()[0]
    assert parent == gujarat
    assert series.coverage(seeded, gujarat) == []  # national evidence is not state evidence
    amd_cov = series.coverage(seeded, amd)
    assert [(c["source_id"], c["points"]) for c in amd_cov] == [("rbi_hpi", 17)]
    assert [(c["source_id"], c["points"]) for c in series.coverage(seeded, india)] == [
        ("rbi_hpi", 17)
    ]


def test_index_cannot_attach_to_locality(seeded):
    loc = seeded.execute(
        "INSERT INTO area(level, name) VALUES ('locality','Bopal') RETURNING id"
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException):
        seeded.execute(
            "INSERT INTO series_point(source_id, measure_type, area_id, source_label, period, "
            "base, value) VALUES ('rbi_hpi','registered_txn_index',%s,'x','Q1.2022-23','b',1)",
            (loc,),
        )


def test_alias_cities_resolve_with_state(seeded):
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    for label, state in [
        ("Gautam Buddha Nagar", "Uttar Pradesh"),
        ("Bidhan Nagar (Excluding Rajarhat)", "West Bengal"),
    ]:
        got = seeded.execute(
            "SELECT p.name FROM area_alias a JOIN area c ON c.id=a.area_id "
            "JOIN area p ON p.id=c.parent_id WHERE a.alias=%s",
            (label,),
        ).fetchone()
        assert got == (state,)
    assert point(seeded, "rbi_hpi", "Bangalore", "Q1.2022-23", "2022-23") == Decimal("98.23")
    assert point(seeded, "nhb_residex", "Bengaluru", "Mar-2025", NHB_FY25) == Decimal(162)


def test_unknown_city_label_fails_naming_it(seeded, tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("sno,city,mar24\n1,Ahmedabad,203\n2,Atlantis,100\n")
    before = seeded.execute("SELECT count(*) FROM area").fetchone()[0]
    with pytest.raises(ImportFailed, match="Atlantis"):
        series.import_series(seeded, path, "nhb_residex", "lender_valuation_index", "t")
    assert seeded.execute("SELECT count(*) FROM area").fetchone()[0] == before
    assert count(seeded, "nhb_residex") == 0
    assert seeded.execute(
        "SELECT outcome FROM import_ledger WHERE source_id='nhb_residex'"
    ).fetchall() == [("failed",)]


def test_every_seed_city_label_has_an_alias(seeded):
    # a regression guard on the seed itself: all 50 NHB and 18 RBI labels (+ All India) resolve
    series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    series.import_series(seeded, RBI18, "rbi_hpi", "registered_txn_index", "2022-23")
    assert count(seeded, "nhb_residex") == 250 and count(seeded, "rbi_hpi") == 323


def test_overlap_mismatch_held_others_accepted(seeded, tmp_path):
    first = tmp_path / "fy25.csv"
    first.write_text("sno,city,mar24\n1,Ahmedabad,203\n")
    series.import_series(seeded, first, "nhb_residex", "lender_valuation_index", "NHB-AR-2024-25")
    later = tmp_path / "fy24.csv"
    later.write_text("sno,city,mar24\n1,Ahmedabad,125.20\n2,Surat,158\n")
    rep = series.import_series(
        seeded, later, "nhb_residex", "lender_valuation_index", "NHB-AR-2023-24"
    )
    assert (rep.held, rep.to_insert) == (1, 1)
    assert rep.held_reasons == {"overlap_mismatch": 1}
    assert point(seeded, "nhb_residex", "Ahmedabad", "Mar-2024", "NHB-AR-2023-24") is None
    assert point(seeded, "nhb_residex", "Surat", "Mar-2024", "NHB-AR-2023-24") == Decimal(158)
    held = seeded.execute(
        "SELECT verdict, norm->>'reason' FROM staging_row WHERE batch_id=%s", (rep.batch_id,)
    ).fetchall()
    assert held == [("held", "overlap_mismatch")]


def test_overlap_within_tolerance_is_accepted(seeded, tmp_path):
    first = tmp_path / "a.csv"
    first.write_text("sno,city,mar24\n1,Ahmedabad,203\n")
    series.import_series(seeded, first, "nhb_residex", "lender_valuation_index", "A")
    other = tmp_path / "b.csv"
    other.write_text("sno,city,mar24\n1,Ahmedabad,203.9\n")
    rep = series.import_series(seeded, other, "nhb_residex", "lender_valuation_index", "B")
    assert (rep.held, rep.to_insert) == (0, 1)


def test_overlap_tolerance_is_per_source(seeded, tmp_path):
    seeded.execute(
        "UPDATE source_registry SET routes = routes || '{\"overlap_tolerance\": 10}' "
        "WHERE id='nhb_residex'"
    )
    first = tmp_path / "a.csv"
    first.write_text("sno,city,mar24\n1,Ahmedabad,203\n")
    series.import_series(seeded, first, "nhb_residex", "lender_valuation_index", "A")
    other = tmp_path / "b.csv"
    other.write_text("sno,city,mar24\n1,Ahmedabad,210\n")
    rep = series.import_series(seeded, other, "nhb_residex", "lender_valuation_index", "B")
    assert rep.held == 0


def test_same_base_revision_held(seeded, tmp_path):
    a = tmp_path / "a.csv"
    a.write_text("sno,city,mar24\n1,Ahmedabad,203\n")
    series.import_series(seeded, a, "nhb_residex", "lender_valuation_index", "A")
    b = tmp_path / "b.csv"
    b.write_text("sno,city,mar24\n1,Ahmedabad,204\n")
    rep = series.import_series(seeded, b, "nhb_residex", "lender_valuation_index", "A")
    assert rep.held_reasons == {"revision": 1}
    assert point(seeded, "nhb_residex", "Ahmedabad", "Mar-2024", "A") == Decimal(203)


def test_quarantined_nhb_fy24_file_is_not_seeded():
    names = {p.name for p in (SEEDS / "data").iterdir()}
    assert "nhb_city_hpi_assessment_FY22_FY24.csv" not in names
    assert not any("FY22_FY24" in n for n in names)


def test_series_rollback_removes_points(seeded):
    rep = series.import_series(seeded, NHB, "nhb_residex", "lender_valuation_index", NHB_FY25)
    importer.rollback(seeded, rep.batch_id)
    assert count(seeded, "nhb_residex") == 0
