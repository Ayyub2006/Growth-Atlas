from datetime import date
from pathlib import Path

import pytest

from atlas_platform import importer, locality, series
from tests.conftest import OBSERVED
from tests.test_guard import COLS, MAPPING, add_source, row, write

SEEDS = Path(__file__).parents[1] / "seeds"
GAZ = SEEDS / "gazetteer" / "ahmedabad.yaml"
ENGINE_GAZ = Path(__file__).parents[2] / "engine" / "config" / "gazetteer" / "ahmedabad.yaml"
D1 = date(2026, 11, 24)
ENGINE_ONLY_KEYS = {
    "gift_city"
}  # engine listing-text labels the platform deliberately does not seed (see the engine file)


@pytest.fixture
def gz(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    locality.seed_gazetteer(pg, GAZ)
    return pg


def mid(conn, raw, city="Ahmedabad"):
    return locality.match_locality(conn, raw, city)


def reviews(conn):
    return conn.execute("SELECT raw_name FROM locality_review").fetchall()


def test_seed_is_complete_and_idempotent(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    n = locality.seed_gazetteer(pg, GAZ)
    assert n == 79
    assert locality.seed_gazetteer(pg, GAZ) == 79
    assert pg.execute("SELECT count(*) FROM area WHERE level='locality'").fetchone() == (79,)


def test_seed_copy_matches_engine_gazetteer():
    if not ENGINE_GAZ.exists():
        pytest.skip("engine gazetteer not present on this host")
    # The engine copy keeps ONE extra listing-text key: gift_city (GIFT City is its own platform city since 2026-11-27,
    # seeds/gazetteer/gift_city.yaml; the engine file documents why). Every other locality must match exactly.
    import yaml

    seed, engine = yaml.safe_load(GAZ.read_text()), yaml.safe_load(ENGINE_GAZ.read_text())
    engine_only = {e["key"] for e in engine["localities"]} - {e["key"] for e in seed["localities"]}
    assert engine_only == ENGINE_ONLY_KEYS, (
        f"undocumented drift between seed and engine: {engine_only ^ ENGINE_ONLY_KEYS}"
    )
    assert seed["localities"] == [
        e for e in engine["localities"] if e["key"] not in ENGINE_ONLY_KEYS
    ]
    assert "GIFT City is a separate city in the Atlas platform" in ENGINE_GAZ.read_text()


def test_south_bopal_and_bopal_are_different(gz):
    south, bopal = mid(gz, "South Bopal"), mid(gz, "Bopal")
    assert south and bopal and south != bopal


def test_spelling_variants_resolve_together(gz):
    assert mid(gz, "Prahladnagar") == mid(gz, "Prahlad Nagar") is not None
    assert mid(gz, "  PRAHLAD  nagar ") == mid(gz, "Prahlad Nagar")


def test_gujarati_alias_resolves(gz):
    assert mid(gz, "બોપલ") == mid(gz, "Bopal")


def test_unknown_goes_to_review_once(gz):
    assert mid(gz, "Nowhere Nagar") is None
    assert mid(gz, "Nowhere Nagar") is None
    assert reviews(gz) == [("Nowhere Nagar",)]


def test_blank_is_ignored_without_review(gz):
    assert mid(gz, "  ") is None
    assert reviews(gz) == []


def test_unknown_city_is_not_matched(gz):
    assert mid(gz, "Bopal", city="Atlantis") is None


def test_address_prefers_most_specific(gz):
    south = mid(gz, "South Bopal")
    got = locality.match_locality_in_address(gz, "Opp. X, South Bopal, Ahmedabad", "Ahmedabad")
    assert got == south


def test_address_plain_bopal(gz):
    got = locality.match_locality_in_address(gz, "Bopal, Ahmedabad", "Ahmedabad")
    assert got == mid(gz, "Bopal")


def test_address_hyphenated_locality_is_one_match(gz):
    got = locality.match_locality_in_address(
        gz, "Near Cross Road, Bopal-Shela, Ahmedabad", "Ahmedabad"
    )
    assert got == mid(gz, "Bopal-Shela")


def test_address_naming_two_localities_goes_to_review(gz):
    got = locality.match_locality_in_address(
        gz, "Shela, near Bopal Cross Road, Ahmedabad", "Ahmedabad"
    )
    assert got is None
    assert [r[0] for r in reviews(gz)] == ["Shela, near Bopal Cross Road, Ahmedabad"]


def test_address_with_no_locality_goes_to_review(gz):
    assert locality.match_locality_in_address(gz, "Plot 5, Somewhere Else", "Ahmedabad") is None
    assert len(reviews(gz)) == 1


ADDR_MAPPING = dict(MAPPING, address="address")


def run_rows(conn, tmp_path, rows):
    add_source(conn, "l_sy", "square_yards")
    cols = [*COLS, "address"]
    path = write(tmp_path, rows, cols=cols)
    rep = importer.stage(conn, path, "l_sy", ADDR_MAPPING, D1, "t", **OBSERVED)
    return importer.commit(conn, rep.batch_id)


def area_of(conn, key):
    return conn.execute(
        "SELECT area_id FROM entity WHERE source_id='l_sy' AND source_key=%s", (key,)
    ).fetchone()[0]


def test_unmatched_locality_row_is_still_committed(gz, tmp_path):
    rep = run_rows(gz, tmp_path, [row("U1", locality="Nowhere Nagar", address="")])
    assert rep.to_insert == 1
    assert area_of(gz, "U1") is None
    assert ("Nowhere Nagar",) in reviews(gz)


def test_matched_locality_sets_area(gz, tmp_path):
    run_rows(gz, tmp_path, [row("M1", locality="Prahladnagar", address="")])
    assert area_of(gz, "M1") == mid(gz, "Prahlad Nagar")


def test_address_used_when_locality_blank(gz, tmp_path):
    run_rows(gz, tmp_path, [row("D1", locality="", address="Opp. X, South Bopal, Ahmedabad")])
    assert area_of(gz, "D1") == mid(gz, "South Bopal")


def test_bopal_and_south_bopal_counts_never_overlap(gz, tmp_path):
    rows = [
        row("B1", locality="Bopal", address=""),
        row("B2", locality="", address="Bopal, Ahmedabad"),
        row("S1", locality="South Bopal", address=""),
        row("S2", locality="", address="Opp. X, South Bopal, Ahmedabad"),
        row("S3", locality="", address="Plot 3, South Bopal"),
    ]
    run_rows(gz, tmp_path, rows)
    bopal, south = mid(gz, "Bopal"), mid(gz, "South Bopal")
    found = {
        r[0]: {
            x[0]
            for x in gz.execute(
                "SELECT source_key FROM entity WHERE source_id='l_sy' AND area_id=%s", (r[0],)
            )
        }
        for r in [(bopal,), (south,)]
    }
    assert found[bopal] == {"B1", "B2"}
    assert found[south] == {"S1", "S2", "S3"}
    assert found[bopal].isdisjoint(found[south])


# GIFT City audit (Nash 2026-11-27). Case-joined words are split ONLY for the district-tagged GIFT City index:
# 22450 "GIFT City RoadNr Dholakuva" (Randesan) is an outside pointer; 21281 "Shram MargGIFT City, Near IOC Petrol Pump"
# (Janaadhar, GIFTCL affordable housing) is inside. Ahmedabad matching is unchanged (the global split is staged).
LANDMARK = "Landmark Living, GIFT City RoadNr Dholakuva Cross Road, TP Scheme No. 5 at Village"
JANAADHAR = "Janaadhar Mangala, Shram MargGIFT City, Near IOC Petrol Pump, Near East Gate"


@pytest.fixture
def gift(pg):
    from atlas_platform.seed import seed_all

    seed_all(pg, SEEDS)
    return pg


def gift_zone(conn, name):
    return conn.execute(
        "SELECT a.id FROM area a JOIN area c ON c.id=a.parent_id WHERE c.name='GIFT City' AND a.name=%s",
        (name,),
    ).fetchone()[0]


def zones(conn):
    return {
        gift_zone(conn, z)
        for z in ("GIFT City (zone not stated)", "GIFT City DTA", "GIFT City SEZ-IFSC")
    }


def test_joined_road_pointer_is_not_inside_gift_city(gift):
    assert locality.match_locality_in_address(gift, LANDMARK, "Gandhinagar") not in zones(gift)


def test_joined_marg_gift_city_is_inside(gift):
    assert locality.match_locality_in_address(gift, JANAADHAR, "Gandhinagar") == gift_zone(
        gift, "GIFT City (zone not stated)"
    )


def test_genuine_gift_zones_still_match(gift):
    assert locality.match_locality_in_address(
        gift, "Tower A, Block 12, GIFT City, Gandhinagar", "Gandhinagar"
    ) == gift_zone(gift, "GIFT City (zone not stated)")
    assert locality.match_locality_in_address(
        gift, "Plot 5, GIFTCity SEZ, Gandhinagar", "Gandhinagar"
    ) == gift_zone(gift, "GIFT City SEZ-IFSC")
    assert locality.match_locality_in_address(
        gift, "Block 9, GIFT City DTA, Gandhinagar", "Gandhinagar"
    ) == gift_zone(gift, "GIFT City DTA")


def test_ahmedabad_matching_is_unchanged_by_the_gift_split(gz):
    # without the split, "RoadSouth" stays one word: the address still resolves to Bopal (the global change is staged)
    got = locality.match_locality_in_address(
        gz, "Safal Parisar RoadSouth Bopal, Bopal, Ahmedabad", "Ahmedabad"
    )
    assert got == mid(gz, "Bopal")
