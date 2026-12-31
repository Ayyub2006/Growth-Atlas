"""Vadodara gazetteer (2026-11-27): district-market areas from GujRERA Vadodara-district addresses. A road named after
two areas never places a project; "Padra Road" (city road) never means Padra town; "Old Padra Road" is its own area."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
VADODARA = SEEDS / "gazetteer" / "vadodara.yaml"


@pytest.fixture
def vz(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, VADODARA, city="Vadodara") == 67
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Vadodara")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_old_padra_road_is_its_own_area_even_followed_by_the_city_name(vz):
    assert place(vz, "Shree Residency, Old Padra Road Vadodara") == "Old Padra Road"


def test_padra_road_never_places_in_padra_town(vz):
    assert place(vz, "Block 12, Padra Road, near Atladra") == "Atladra"


def test_a_road_named_after_two_areas_never_places_but_the_named_area_does(vz):
    assert (
        place(vz, "F.P. No. 67, T.P. No. 01, Nr. New Ambe School Harni-Sama Link Road, Harni")
        == "Harni"
    )
    assert place(vz, "Courtyard Highstreet, Vasna Bhayli Main Road") is None


def test_taluka_label_never_places(vz):
    assert place(vz, "Block No. 8, Moje Ampad, Ta. Padra") == "Ampad"
