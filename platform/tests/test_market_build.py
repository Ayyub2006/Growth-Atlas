"""Fact layer and market cards from staged listings (migration 0046): tiers, exclusions, ranges, sale and rent never mix (test-first)."""

from pathlib import Path

import pytest

from atlas_platform import districts, ingest, locality, market, series, stage
from tests.test_ingest_raw import _drop
from tests.test_stage_listings import COLS, row

SEEDS = Path(__file__).parents[1] / "seeds"


@pytest.fixture
def seeded(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, SEEDS / "gazetteer" / "ahmedabad.yaml")
    districts.seed_districts(pg, SEEDS / "gazetteer" / "gujarat_districts.yaml")
    return pg


def build(pg, tmp_path, rows, name="listings_magicbricks_sale_gujarat_latest_2026-11-26.csv"):
    _drop(tmp_path, rows, columns=COLS, name=name)
    ingest.load_drop(pg, tmp_path, operator="t")
    batch = pg.execute("SELECT max(id) FROM raw.file_batch").fetchone()[0]
    stage.stage_batch(pg, batch)
    return market.build_listings(pg)


def listing(pg, key):
    return pg.execute(
        "SELECT tier, x_reason, area_id IS NOT NULL, price_inr, price_unit FROM fact.listing WHERE identity_key=%s",
        (key,),
    ).fetchone()


DIRECT = "/propertyDetails/2-BHK-1000-Sq-ft-Flat&id=4d42"


def ah(i, price, loc="Bopal", link=DIRECT, **kw):
    return row(
        "magicbricks", f"2 BHK Flat for Sale in {loc}", str(price), f"n{i}", city="ahmedabad", loc=loc, bhk="2", area="1000",
        basis="carpet", link=link, **kw,
    )  # fmt: skip


def test_one_fact_listing_per_identity_with_the_latest_price_and_its_sightings(seeded, tmp_path):
    a, b = ah(1, 5_000_000), ah(1, 5_400_000)
    a[COLS.index("observed_at")], b[COLS.index("observed_at")] = (
        "2026-11-25T10:00:00",
        "2026-11-25T20:00:00",
    )
    rep = build(seeded, tmp_path, [a, b])
    assert rep["listings"] == 1
    assert listing(seeded, "mb:sale:n1")[3] == 5_400_000
    assert seeded.execute("SELECT n_sightings FROM fact.listing").fetchone()[0] == 2


def test_tiers_locality_match_city_level_and_every_exclusion_keeps_the_row(seeded, tmp_path):
    rows = [
        ah(1, 5_000_000),  # A: Bopal is in the Ahmedabad gazetteer
        ah(2, 6_000_000, loc="Ahmedabad"),  # C: the locality text is the city
        ah(3, 7_000_000, loc="Unknownville"),  # C: not in the dictionary
        ah(4, 8_000_000, pt="plot"),  # X: title says flat, type says plot
        row(
            "magicbricks", "2 BHK Flat for Sale in Bopal", "", "n5", city="ahmedabad", loc="Bopal"
        ),  # X: no price
        ah(6, 9_900_000_000),  # X: implausible total
    ]
    rep = build(seeded, tmp_path, rows)
    got = {k: listing(seeded, f"mb:sale:n{k}") for k in range(1, 7)}
    assert got[1][:3] == ("A", None, True)
    assert got[2][:3] == ("C", None, False) and got[3][:3] == ("C", None, False)
    assert (
        got[4][:2] == ("X", "ptype_title_conflict")
        and got[5][:2] == ("X", "no_price")
        and got[6][:2] == ("X", "price_outlier")
    )
    assert rep["listings"] == 6  # nothing dropped


def _cards(pg, **where):
    q = "SELECT a.level::text, a.name, listing_type, segment, ptype, area_basis, price_unit, tier, low, high, n_listings, n_families, confidence FROM market_card_calc k JOIN area a ON a.id=k.area_id"
    conds = " AND ".join(f"{k}=%s" for k in where)
    return pg.execute(
        q + (" WHERE " + conds if conds else "") + " ORDER BY 1,2,3,4,5,6,7", tuple(where.values())
    ).fetchall()


def test_locality_card_is_a_widened_outward_rounded_range_with_n_and_confidence(seeded, tmp_path):
    prices = [4_000_000, 5_000_000, 6_000_000, 7_000_000, 10_000_000]
    build(seeded, tmp_path, [ah(i, p) for i, p in enumerate(prices)])
    market.build_cards(seeded)
    (card,) = (
        _cards(seeded, level="locality", price_unit="total")
        if False
        else [c for c in _cards(seeded) if c[0] == "locality" and c[6] == "total"]
    )
    assert card[:7] == ("locality", "Bopal", "sale", "residential", "flat", "unknown", "total")
    assert card[7:] == (
        "range",
        3_400_000,
        11_500_000,
        5,
        1,
        "indicative",
    )  # min -15 percent .. max +15 percent, single source


def test_below_minimum_n_no_card_and_rent_never_enters_a_sale_card(seeded, tmp_path):
    build(seeded, tmp_path, [ah(i, 5_000_000 + i) for i in range(4)])  # n = 4 < 5
    market.build_cards(seeded)
    assert [c for c in _cards(seeded) if c[0] == "locality"] == []
    rent = [
        row(
            "magicbricks_rent",
            "2 BHK Flat for Rent in Bopal",
            str(20_000 + i * 1000),
            f"r{i}",
            city="ahmedabad",
            loc="Bopal",
            bhk="2",
            area="900",
            basis="carpet",
            lt="rent",
        )
        for i in range(6)
    ]
    build(seeded, tmp_path, rent, name="listings_magicbricks_rent_gujarat_latest_2026-11-26.csv")
    market.build_cards(seeded)
    rent_cards = [c for c in _cards(seeded) if c[0] == "locality" and c[2] == "rent"]
    assert sorted(c[6] for c in rent_cards) == ["per_month", "per_sqft_per_month"]
    (monthly,) = [c for c in rent_cards if c[6] == "per_month"]
    assert monthly[8:10] == (17_000, 28_800)
    assert not [c for c in _cards(seeded) if c[2] == "sale" and c[0] == "locality"]


def test_city_cards_use_city_level_rows_and_per_sqft_cards_respect_the_basis(seeded, tmp_path):
    rows = [
        ah(i, 5_000_000 + i * 100_000, loc="Ahmedabad") for i in range(5)
    ]  # city-level locality text: tier C
    rows += [
        row(
            "magicbricks",
            "2 BHK Flat for Sale in Surat",
            str(4_000_000 + i * 50_000),
            f"s{i}",
            city="surat",
            loc="Surat",
            bhk="2",
            area="1000",
            basis="super_built_up",
        )
        for i in range(5)
    ]
    build(seeded, tmp_path, rows)
    market.build_cards(seeded)
    city = [c for c in _cards(seeded) if c[0] == "city"]
    assert {(c[1], c[6], c[5]) for c in city} == {
        ("Ahmedabad", "total", "unknown"), ("Ahmedabad", "per_sqft", "carpet"),
        ("Surat", "total", "unknown"), ("Surat", "per_sqft", "super_built_up"),
    }  # fmt: skip
    assert market.build_cards(seeded)["cards"] == len(_cards(seeded))  # idempotent rebuild


def test_provenance_is_separate_from_identity_a_native_id_without_a_direct_link_is_tier_b(
    seeded, tmp_path
):
    build(
        seeded,
        tmp_path,
        [
            ah(1, 5_000_000),
            ah(2, 5_100_000, link=""),
            ah(3, 5_200_000, link="https://x/y/4835/project"),
        ],
    )
    tiers = dict(seeded.execute("SELECT identity_key, tier FROM fact.listing").fetchall())
    assert tiers == {"mb:sale:n1": "A", "mb:sale:n2": "B", "mb:sale:n3": "B"}


def test_proptiger_starting_prices_never_enter_a_range_but_the_rows_stay(seeded, tmp_path):
    pt = [
        row("proptiger", "Project", str(2_000_000 + i), f"p{i}", city="ahmedabad", loc="Bopal")
        for i in range(6)
    ]
    rep = build(
        seeded, tmp_path, pt, name="listings_proptiger_sale_projects_gujarat_latest_2026-11-26.csv"
    )
    market.build_cards(seeded)
    assert rep["listings"] == 6 and rep["tiers"] == {"X": 6}
    assert (
        seeded.execute("SELECT DISTINCT x_reason FROM fact.listing").fetchone()[0]
        == "price_role_starting"
    )
    assert _cards(seeded) == []


def test_bhk_is_read_from_the_title_when_the_source_column_is_blank(seeded, tmp_path):
    b = row("magicbricks", "3 BHK Flat for Sale in Bopal", "1", "b1", city="ahmedabad", bhk="")
    _drop(
        tmp_path, [b], columns=COLS, name="listings_magicbricks_sale_gujarat_latest_2026-11-26.csv"
    )
    ingest.load_drop(seeded, tmp_path, operator="t")
    stage.stage_batch(seeded, seeded.execute("SELECT max(id) FROM raw.file_batch").fetchone()[0])
    assert seeded.execute("SELECT bhk FROM stage.listing_row").fetchone()[0] == "3"


def test_typical_band_is_the_middle_eighty_percent_and_only_for_large_buckets(seeded, tmp_path):
    prices = [5_000_000 + i * 100_000 for i in range(24)] + [
        900_000_000
    ]  # one extreme tail, kept in the full range
    build(seeded, tmp_path, [ah(i, p) for i, p in enumerate(prices)])
    market.build_cards(seeded)
    low, high, tl, th = seeded.execute(
        "SELECT low, high, typical_low, typical_high FROM market_card_calc k JOIN area a ON a.id=k.area_id "
        "WHERE a.name='Bopal' AND k.price_unit='total'"
    ).fetchone()
    assert high > 900_000_000 and tl >= low and th < 10_000_000 and tl >= 5_000_000
    small = [ah(100 + i, 5_000_000 + i) for i in range(6)]
    build(seeded, tmp_path, small, name="listings_magicbricks_sale_gujarat_latest_2026-11-27.csv")
    market.build_cards(seeded)
    assert (
        seeded.execute(
            "SELECT count(*) FROM market_card_calc WHERE typical_low IS NOT NULL AND n_listings < 20"
        ).fetchone()[0]
        == 0
    )


def test_every_city_with_locality_areas_links_its_listings_not_only_ahmedabad(seeded, tmp_path):
    """2026-11-30: Surat, Vadodara, Rajkot ... listings stayed city-level (tier C) because the link was Ahmedabad-only. Exact name, alias or a unique
    exact/folded spelling links; a city-level text, an unknown place and a merely similar name stay tier C."""
    from atlas_platform.areas import get_or_create_area

    gujarat = seeded.execute("SELECT id FROM area WHERE level='state' AND name='Gujarat'").fetchone()[0]
    surat = get_or_create_area(seeded, "city", "Surat", gujarat)
    vesu = get_or_create_area(seeded, "locality", "Vesu", surat)
    jp = get_or_create_area(seeded, "locality", "Jahangirpura", surat)
    mk = lambda i, loc: row("magicbricks", f"2 BHK Flat for Sale in {loc}", "6000000", f"s{i}", city="surat", loc=loc, bhk="2", area="1000", basis="carpet", link=DIRECT)
    build(seeded, tmp_path, [mk(1, "Vesu"), mk(2, "Jahangir Pura"), mk(3, "Surat"), mk(4, "Nowhere Colony"), mk(5, "Vesoo Nagar")])
    got = {k: seeded.execute("SELECT tier, area_id FROM fact.listing WHERE identity_key=%s", (f"mb:sale:s{i}",)).fetchone() for i, k in enumerate(["vesu", "jp", "city", "none", "similar"], 1)}
    assert got["vesu"] == ("A", vesu)  # exact name
    assert got["jp"] == ("A", jp)  # "Jahangir Pura" is the same name spelled with a space (folded match)
    assert got["city"][1] is None and got["none"][1] is None and got["similar"][1] is None  # never a guess
