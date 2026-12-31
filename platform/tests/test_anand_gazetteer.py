"""Anand gazetteer (2026-11-27): district-market areas from GujRERA Anand-district addresses. Roads named after two places
(Karamsad-Vidyanagar Road, Anand-Sojitra Road) never place a project; the named area wins; taluka labels are never areas."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
ANAND = SEEDS / "gazetteer" / "anand.yaml"


@pytest.fixture
def az(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, ANAND, city="Anand") == 20
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Anand")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_two_place_roads_never_place_but_the_named_area_does(az):
    assert place(az, "Plot 3, Karamsad Vidyanagar Road, Karamsad") == "Karamsad"
    assert place(az, "Plot 3, Karamsad Vidyanagar Road") is None
    assert place(az, "Behind Vivah Party Plot, Anand Sojitra Road, Karamsad") == "Karamsad"


def test_taluka_labels_never_place(az):
    assert place(az, "Survey 8, Ta. Umreth, Dist. Anand") is None
    assert place(az, "Survey 8, Umreth, Dist. Anand") == "Umreth"
