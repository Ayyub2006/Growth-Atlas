"""Migration 0043: rent and commercial price cards live in their own table, never in the sale residential cards (test-first)."""

from pathlib import Path

import psycopg
import pytest

from atlas_platform import districts, locality, publish, series
from tests.conftest import API_TEST_ROLE

SEEDS = Path(__file__).parents[1] / "seeds"


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    districts.seed_districts(pg, SEEDS / "gazetteer" / "gujarat_districts.yaml")
    return pg


COLS = "area_id, listing_type, segment, ptype, area_basis, price_unit, tier, low, high, n_listings, n_families"


def _area(conn, name="Bopal"):
    return conn.execute(
        "SELECT id FROM area WHERE level='locality' AND name=%s", (name,)
    ).fetchone()[0]


def _put(
    conn,
    area,
    lt="rent",
    seg="residential",
    pt="flat",
    basis="unknown",
    unit="per_month",
    tier="range",
    low=15000,
    high=60000,
    n=40,
    f=2,
):
    conn.execute(
        f"INSERT INTO market_card_calc({COLS}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (area, lt, seg, pt, basis, unit, tier, low, high, n, f),
    )


def test_a_valid_rent_range_and_a_commercial_sale_range_are_accepted(seeded):
    a = _area(seeded)
    _put(seeded, a)
    _put(
        seeded,
        a,
        lt="sale",
        seg="commercial",
        pt="office",
        unit="total",
        low=2_000_000,
        high=90_000_000,
    )
    assert seeded.execute("SELECT count(*) FROM market_card_calc").fetchone()[0] == 2


@pytest.mark.parametrize(
    "kw",
    [
        {"lt": "rent", "unit": "total"},  # a rent card can never carry a sale unit
        {"lt": "sale", "unit": "per_month"},
        {"seg": "commercial", "pt": "flat"},  # commercial never uses a residential ptype
        {"seg": "residential", "pt": "office"},
        {"tier": "range", "n": 4},  # minimum n for a range is 5
        {"tier": "range", "low": None},
        {"tier": "range", "low": 90000, "high": 10000},
        {"tier": "range", "low": 0},
        {"tier": "figure"},  # a market card is never a single figure
        {"lt": "lease"},
        {"basis": "gross"},
    ],
)
def test_the_table_refuses_unsafe_cards(seeded, kw):
    a = _area(seeded)
    with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
        _put(seeded, a, **kw)


def test_coming_soon_carries_no_numbers(seeded):
    a = _area(seeded)
    _put(seeded, a, tier="coming_soon", low=None, high=None, n=2)
    with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
        _put(seeded, a, pt="house", tier="coming_soon", low=1, high=2, n=2)


def test_the_public_view_masks_suppressed_cards_and_has_no_single_figure_column(seeded):
    a = _area(seeded)
    _put(seeded, a)
    seeded.execute("UPDATE market_card_calc SET suppressed = true WHERE area_id=%s", (a,))
    cols = [
        r[0]
        for r in seeded.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='published' AND table_name='market_card'"
        )
    ]
    assert "figure" not in cols and {
        "city",
        "state",
        "slug",
        "listing_type",
        "segment",
        "ptype",
        "area_basis",
        "price_unit",
        "tier",
        "low",
        "high",
        "n_listings",
        "n_families",
    } <= set(cols)
    row = seeded.execute(
        "SELECT tier, low, high, n_listings FROM published.market_card WHERE slug='bopal'"
    ).fetchone()
    assert row == ("updating", None, None, None)


def test_adding_market_cards_never_changes_the_sale_residential_cards(seeded):
    before = seeded.execute(
        "SELECT count(*), count(*) FILTER (WHERE tier <> 'coming_soon') FROM published.locality_card"
    ).fetchone()
    a = _area(seeded)
    _put(seeded, a)
    _put(seeded, a, lt="sale", unit="total")
    publish.publish(seeded)
    after = seeded.execute(
        "SELECT count(*), count(*) FILTER (WHERE tier <> 'coming_soon') FROM published.locality_card"
    ).fetchone()
    assert before == after


def test_the_public_role_reads_the_view_but_not_the_table(seeded, public_login_dsn):
    a = _area(seeded)
    _put(seeded, a)
    seeded.execute(
        f"SET LOCAL ROLE {API_TEST_ROLE}"
    )  # same transaction: nothing is committed, no pollution of other tests
    try:
        assert seeded.execute("SELECT count(*) FROM published.market_card").fetchone()[0] >= 1
        with pytest.raises(psycopg.errors.InsufficientPrivilege), seeded.transaction():
            seeded.execute("SELECT count(*) FROM market_card_calc")
    finally:
        seeded.execute("RESET ROLE")


def _city(conn, name="Ahmedabad"):
    return conn.execute("SELECT id FROM area WHERE level='city' AND name=%s", (name,)).fetchone()[0]


def test_a_city_level_card_is_publicly_readable_with_city_and_state(seeded, public_login_dsn):
    c = _city(seeded)
    _put(seeded, c, lt="sale", unit="total", low=1_500_000, high=95_000_000, n=300, f=3)
    seeded.execute(f"SET LOCAL ROLE {API_TEST_ROLE}")
    try:
        row = seeded.execute(
            "SELECT level, city, state, slug, tier, low, high, n_listings FROM published.market_card WHERE level='city'"
        ).fetchone()
    finally:
        seeded.execute("RESET ROLE")
    assert row == ("city", "Ahmedabad", "Gujarat", "ahmedabad", "range", 1_500_000, 95_000_000, 300)


def test_a_single_source_range_is_allowed_and_corroboration_needs_two_families(seeded):
    a = _area(seeded)
    _put(seeded, a, n=12, f=1)  # single source, adequately sampled: shown, labelled indicative
    assert (
        seeded.execute(
            "SELECT confidence FROM published.market_card WHERE slug='bopal'"
        ).fetchone()[0]
        == "indicative"
    )
    with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
        seeded.execute(
            "UPDATE market_card_calc SET confidence='corroborated' WHERE area_id=%s", (a,)
        )
    seeded.execute(
        "UPDATE market_card_calc SET confidence='corroborated', n_families=2 WHERE area_id=%s", (a,)
    )


def test_a_retired_locality_never_resurfaces_through_market_cards(seeded):
    city = _city(seeded)
    old = locality._area(seeded, "locality", "GIFT City", city)
    _put(seeded, old)
    assert (
        seeded.execute(
            "SELECT count(*) FROM published.market_card WHERE name='GIFT City'"
        ).fetchone()[0]
        == 1
    )
    seeded.execute(
        "INSERT INTO retired_locality(area_id, moved_to_path) VALUES (%s, '/gujarat/gift-city')",
        (old,),
    )
    assert (
        seeded.execute(
            "SELECT count(*) FROM published.market_card WHERE name='GIFT City'"
        ).fetchone()[0]
        == 0
    )


def test_a_typical_band_needs_twenty_listings_and_must_sit_inside_the_full_range(seeded):
    a = _area(seeded)
    ok = "INSERT INTO market_card_calc(area_id, listing_type, segment, ptype, area_basis, price_unit, tier, low, high, n_listings, n_families, typical_low, typical_high) VALUES (%s,'sale','residential','flat','unknown','total','range',%s,%s,%s,1,%s,%s)"
    seeded.execute(ok, (a, 1_000_000, 90_000_000, 50, 4_000_000, 20_000_000))
    row = seeded.execute(
        "SELECT typical_low, typical_high FROM published.market_card WHERE slug='bopal'"
    ).fetchone()
    assert (row[0], row[1]) == (4_000_000, 20_000_000)
    for args in (
        (_area(seeded, "Shela"), 1_000_000, 90_000_000, 10, 4_000_000, 20_000_000),  # n < 20
        (
            _area(seeded, "Shela"),
            1_000_000,
            90_000_000,
            50,
            500_000,
            20_000_000,
        ),  # typical below the full range
        (_area(seeded, "Shela"), 1_000_000, 90_000_000, 50, 30_000_000, 20_000_000),  # inverted
    ):
        with pytest.raises(psycopg.errors.CheckViolation), seeded.transaction():
            seeded.execute(ok, args)
