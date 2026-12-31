"""Rajkot gazetteer (2026-11-27): district-market areas from GujRERA Rajkot-district addresses. Taluka / revenue-division labels
are never areas; the multi-area 150 Feet Ring Road never places a project; road-named areas (University Road) are areas."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
RAJKOT = SEEDS / "gazetteer" / "rajkot.yaml"


@pytest.fixture
def rz(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, RAJKOT, city="Rajkot") == 40
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Rajkot")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_ring_road_never_places_but_the_named_area_does(rz):
    assert place(rz, "Block 4, Mavdi, 150 Feet Ring Road, Rajkot") == "Mavdi"
    assert place(rz, "Plot 9, 150 Feet Ring Road, Rajkot") is None


def test_taluka_labels_are_not_areas(rz):
    assert place(rz, "R.S. No. 167, Haripar Pal, Taluka Lodhika") is None
    assert place(rz, "Survey 12, Moje Lodhika, Rajkot") == "Lodhika"


def test_road_named_areas_are_areas(rz):
    assert place(rz, "Opp. Indian Park, University Road, Rajkot") == "University Road"
