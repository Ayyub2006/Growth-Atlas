from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from atlas_platform import districts, gujrera, locality, series
from tests.test_gujrera import AS_OF, prow, write_rows

SEEDS = Path(__file__).parents[1] / "seeds"
RBI_AMD = SEEDS / "data" / "rbi_hpi_ahmedabad_all_bases.csv"
VIEWS = ["city_index", "locality_card", "district_pipeline", "project_public"]


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    districts.seed_districts(pg, SEEDS / "gazetteer" / "gujarat_districts.yaml")
    return pg


def as_public(conn, sql, params=()):
    """Run a query under the atlas_public group role inside the test transaction."""
    conn.execute("SET LOCAL ROLE atlas_public")
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.execute("RESET ROLE")


def test_login_role_reads_only_published(public_login_dsn):
    with psycopg.connect(public_login_dsn, autocommit=True) as conn:
        for view in VIEWS + ["city_gate", "export_coverage", "page_lastmod"]:
            conn.execute(f"SELECT * FROM published.{view} LIMIT 1").fetchall()
        for forbidden in (
            "public.entity",
            "public.observation",
            "pii.contact",
            "public.series_point",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT 1 FROM {forbidden}")


def test_login_role_cannot_read_any_raw_table(public_login_dsn):
    with psycopg.connect(public_login_dsn, autocommit=True) as conn:
        tables = conn.execute(
            "SELECT schemaname || '.' || tablename FROM pg_tables "  # pg_tables lists every table
            "WHERE schemaname IN ('public','pii') "
            # PostGIS reference data (EPSG codes), world-readable by design, holds no platform data.
            "AND tablename <> 'spatial_ref_sys'"
        ).fetchall()
        assert tables, "positive control: raw tables exist"
        for (name,) in tables:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT 1 FROM {name} LIMIT 1")


def test_no_contact_field_in_any_published_view(pg):
    cols = pg.execute(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema='published'"
    ).fetchall()
    assert any(t == "project_public" for t, _ in cols)
    bad = [
        c for c in cols if any(w in c[1] for w in ("phone", "email", "contact", "seller", "pii"))
    ]
    assert bad == []


def test_locality_card_bopal_is_coming_soon_with_null_numbers(seeded):
    rows = as_public(
        seeded,
        "SELECT tier, low, high, figure, families_used, price_as_of FROM published.locality_card "
        "WHERE city='Ahmedabad' AND slug='bopal'",
    )
    assert len(rows) == 12  # 3 property types x (3 known area bases + the unspecified-basis bucket)
    assert set(rows) == {("coming_soon", None, None, None, 0, None)}


def test_locality_slugs_are_unique_per_city(seeded):
    dupes = seeded.execute(
        "SELECT city, slug, ptype, area_basis, count(*) FROM published.locality_card "
        "GROUP BY 1,2,3,4 HAVING count(*)>1"
    ).fetchall()
    total = seeded.execute("SELECT count(DISTINCT slug) FROM published.locality_card").fetchone()[0]
    assert dupes == [] and total == 79


def test_card_table_refuses_a_number_on_a_coming_soon_tier(seeded):
    area = seeded.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]
    with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
        seeded.execute(
            "INSERT INTO locality_card_calc(area_id, ptype, area_basis, tier, low, high) "
            "VALUES (%s,'flat','carpet','coming_soon',0,0)",
            (area,),
        )


def test_city_index_latest_rbi_point_is_provisional_and_has_yoy(seeded):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    rows = as_public(
        seeded,
        "SELECT period, base, provisional, value, yoy_pct, as_of FROM published.city_index "
        "WHERE city='Ahmedabad' AND measure='rbi_hpi' ORDER BY base, as_of DESC",
    )
    latest = [r for r in rows if r[0] == "Q1.2026-27"]
    assert latest and all(r[2] is True for r in latest)
    assert latest[0][5] == date(2026, 6, 30)
    older = [r for r in rows if r[0] == "Q3.2025-26"]
    assert older and all(r[2] is False for r in older)
    with_yoy = [r for r in rows if r[4] is not None]
    assert with_yoy, "a point with a year-ago point has a yoy"


def test_disabled_source_leaves_city_index(seeded):
    series.import_series(seeded, RBI_AMD, "rbi_hpi", "registered_txn_index", None)
    seeded.execute("UPDATE source_registry SET enabled=false WHERE id='rbi_hpi'")
    rows = as_public(seeded, "SELECT 1 FROM published.city_index WHERE measure='rbi_hpi'")
    assert rows == []


def _gujrera(conn, tmp_path, rows):
    return gujrera.import_gujrera(conn, write_rows(tmp_path, rows), AS_OF)


def test_absent_district_is_null_not_zero_and_present_district_counts(seeded, tmp_path):
    _gujrera(
        seeded,
        tmp_path,
        [
            prow(1, "100", "200", district="Ahmedabad", completion_date="31/12/2028"),
            prow(2, "100", "200", district="Ahmedabad"),
            prow(3, "100", "200", district="Sabar Kantha"),
        ],
    )
    got = {
        r[0]: r[1:]
        for r in as_public(
            seeded,
            "SELECT district, projects_total, future_completion, status "
            "FROM published.district_pipeline WHERE state='Gujarat'",
        )
    }
    assert len(got) == 34
    assert got["Ahmedabad"] == (2, 1, "ok")
    assert got["Sabarkantha"] == (1, 0, "ok")
    assert got["Narmada"] == (None, None, "no_records_in_export")
    assert not any(v[0] == 0 for v in got.values()), "an absent district is never 0"


def test_district_spelling_variants_are_one_district(seeded, tmp_path):
    rows = [
        prow(1, "1", "2", district="Chhota Udaipur"),
        prow(2, "1", "2", district="Chhotaudepur"),
        prow(3, "1", "2", district="Panchmahals"),
    ]
    _gujrera(seeded, tmp_path, rows)
    got = dict(
        as_public(
            seeded,
            "SELECT district, projects_total FROM published.district_pipeline "
            "WHERE district IN ('Chhota Udaipur','Panchmahal')",
        )
    )
    assert got == {"Chhota Udaipur": 2, "Panchmahal": 1}


def test_export_coverage_is_separate_from_district_rows(seeded, tmp_path):
    _gujrera(
        seeded,
        tmp_path,
        [prow(1, "1", "2"), prow(2, "1", "2", district="Atlantis")],
    )
    row = as_public(
        seeded,
        "SELECT rows_in_export, site_reported, as_of, unmatched_district_rows "
        "FROM published.export_coverage WHERE source='gujrera'",
    )
    assert row == [(2, 17802, AS_OF, 1)]


def test_project_public_hides_unusable_prices_and_keeps_swapped_flag(seeded, tmp_path):
    _gujrera(
        seeded,
        tmp_path,
        [
            prow(1, "10957500", "5368600"),
            prow(2, "", ""),
            prow(3, "0", "5000000"),
        ],
    )
    rows = {
        r[0]: r[1:]
        for r in as_public(
            seeded,
            "SELECT entity_id, declared_unit_price_min, declared_unit_price_max, bounds_swapped, "
            "price_quality "
            "FROM published.project_public ORDER BY entity_id",
        )
    }
    by_quality = {v[3]: v for v in rows.values()}
    assert by_quality["ok"][:3] == (Decimal(5368600), Decimal(10957500), True)
    assert by_quality["missing"][:3] == (None, None, False)
    assert by_quality["source_zero"][:3] == (None, None, False)


def test_card_table_refuses_a_made_up_basis_or_type_but_allows_the_unspecified_basis(seeded):
    area = seeded.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]
    for ptype, basis in (("flat", "weird"), ("commercial", "carpet")):
        with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
            seeded.execute(
                "INSERT INTO locality_card_calc(area_id, ptype, area_basis, tier) "
                "VALUES (%s,%s,%s,'coming_soon')",
                (area, ptype, basis),
            )


def test_the_unspecified_basis_bucket_is_a_valid_card(seeded):
    area = seeded.execute("SELECT id FROM area WHERE name='Bopal'").fetchone()[0]
    seeded.execute(
        "INSERT INTO locality_card_calc(area_id, ptype, area_basis, tier, low, high, families_used) "
        "VALUES (%s,'flat','unknown','range',4000,6000,1)",
        (area,),
    )
    assert seeded.execute(
        "SELECT tier FROM published.locality_card WHERE slug='bopal' AND ptype='flat' AND area_basis='unknown'"
    ).fetchone() == ("range",)


def test_gujrera_source_off_empties_project_views(seeded, tmp_path):
    _gujrera(seeded, tmp_path, [prow(1, "1", "2")])
    seeded.execute("UPDATE source_registry SET enabled=false WHERE id='gujrera'")
    assert as_public(seeded, "SELECT 1 FROM published.project_public") == []
    total = as_public(
        seeded, "SELECT projects_total FROM published.district_pipeline WHERE district='Ahmedabad'"
    )
    assert total == [(None,)]


def test_future_completion_compares_to_the_exact_as_of_date(seeded, tmp_path):
    _gujrera(
        seeded,
        tmp_path,
        [
            prow(1, "1", "2", completion_date="10/11/2026"),  # before as-of 2026-11-24
            prow(2, "1", "2", completion_date="24/11/2026"),  # on as-of: not after it
            prow(3, "1", "2", completion_date="25/11/2026"),  # after as-of
        ],
    )
    rows = as_public(
        seeded,
        "SELECT projects_total, future_completion FROM published.district_pipeline "
        "WHERE district='Ahmedabad'",
    )
    assert rows == [(3, 1)]


RBI_18 = SEEDS / "data" / "rbi_hpi_18cities_base2022_23.csv"
PUBLISHED_STATS = SEEDS / "published_stats.yaml"


def test_national_yoy_uses_rbi_published_figure_not_rounded_derivation(seeded):
    """RBI Q1 FY2026-27 release (prid=63436): all-India YoY 3.6%. Rounded indices give 3.65 -> 3.7."""
    series.import_series(seeded, RBI_18, "rbi_hpi", "registered_txn_index", "2022-23")
    series.load_published_stats(seeded, PUBLISHED_STATS)
    rows = as_public(
        seeded,
        "SELECT yoy_pct, yoy_basis FROM published.city_index "
        "WHERE level='country' AND measure='rbi_hpi' AND period='Q1.2026-27'",
    )
    assert rows == [(Decimal("3.6"), "published")]


def test_city_yoy_from_rounded_indices_is_labelled_derived(seeded):
    series.import_series(seeded, RBI_18, "rbi_hpi", "registered_txn_index", "2022-23")
    series.load_published_stats(seeded, PUBLISHED_STATS)
    rows = as_public(
        seeded,
        "SELECT yoy_basis FROM published.city_index "
        "WHERE city='Ahmedabad' AND measure='rbi_hpi' AND period='Q1.2026-27'",
    )
    assert rows == [("derived_from_index",)]
