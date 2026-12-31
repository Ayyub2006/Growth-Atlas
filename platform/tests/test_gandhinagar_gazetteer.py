"""Gandhinagar gazetteer (2026-11-27): district-market areas from GujRERA Gandhinagar-district addresses.
GIFT City is its own city (gift_city.yaml, 21 member projects): an address that names GIFT City never becomes a Gandhinagar area
through the GIFT words; Ahmedabad-market names (Adalaj, Bhat, Kalol) and taluka labels never become areas here."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
GNR = SEEDS / "gazetteer" / "gandhinagar.yaml"


@pytest.fixture
def gz2(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, GNR, city="Gandhinagar") == 24
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Gandhinagar")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_gift_city_member_address_never_places_in_a_gandhinagar_area(gz2):
    assert (
        place(gz2, "Janaadhar Mangala, Shram MargGIFT City, Near IOC Petrol Pump, Near East Gate")
        is None
    )


def test_a_project_named_near_gift_city_but_in_a_village_is_that_village(gz2):
    assert place(gz2, "Aurelia, GIFT CITY-PDPU Road, Nr. GNLU Koba,") == "Koba"


def test_ahmedabad_market_names_and_taluka_labels_are_not_areas_here(gz2):
    assert place(gz2, "Block 3, Adalaj, Ta. Gandhinagar") is None
    assert place(gz2, "Survey 9, Kalol, Dist. Gandhinagar") is None
    assert place(gz2, "Plot 4, Sargasan, Gandhinagar") == "Sargasan"


def test_numbered_sector_only_when_the_address_names_it(gz2):
    assert place(gz2, "Plot 12, Sector 26, Gandhinagar") == "Sector 26"
    assert (
        place(gz2, "Plot 12, Gandhinagar Sector 26") == "Sector 26"
    )  # city name directly before the sector (was suppressed)
    assert place(gz2, "Plot 12, Gandhinagar Sector-6") == "Sector 6"
    assert place(gz2, "Plot 12, Gandhinagar") is None
    assert place(gz2, "Plot 12, Gandhinagar Sector") is None  # no number named: no area
