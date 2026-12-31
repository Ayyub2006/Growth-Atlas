"""Bhavnagar gazetteer (2026-11-27): district-market areas from GujRERA Bhavnagar-district addresses. The 11 talukas are
administrative context (bhavnagar.nic.in): their labels never place a project and are not areas."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
BHAVNAGAR = SEEDS / "gazetteer" / "bhavnagar.yaml"


@pytest.fixture
def bz(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, BHAVNAGAR, city="Bhavnagar") == 33
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Bhavnagar")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_taluka_labels_never_place_a_project(bz):
    assert place(bz, "Survey 12, Moje Fulsar, Taluka Ghogha, Bhavnagar") == "Fulsar"
    assert place(bz, "Plot 4, Ta. Sihor, Dist. Bhavnagar") is None


def test_named_areas_place_and_two_areas_do_not(bz):
    assert place(bz, "TP 3, Block 8, Tarsamiya, Bhavnagar") == "Tarsamiya"
    assert place(bz, "Opp. Plaza, Kaliyabid Vadva Road, Bhavnagar") is None


def test_ring_road_never_places(bz):
    assert place(bz, "Plot 9, Ring Road, Bhavnagar") is None
