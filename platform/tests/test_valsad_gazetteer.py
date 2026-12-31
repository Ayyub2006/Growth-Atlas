"""Valsad gazetteer (2026-11-27): district-market areas from GujRERA Valsad-district addresses. Vapi is the fallback town: it
counts only when no more specific place (Chala, Dungra, Gitanagar) is also named. Taluka labels are never areas."""

from pathlib import Path

import pytest

from atlas_platform import locality, series

SEEDS = Path(__file__).parents[1] / "seeds"
VALSAD = SEEDS / "gazetteer" / "valsad.yaml"


@pytest.fixture
def vz2(pg):
    series.load_sources(pg, SEEDS / "sources.yaml")
    assert locality.seed_gazetteer(pg, VALSAD, city="Valsad") == 22
    return pg


def place(conn, address):
    aid = locality.match_locality_in_address(conn, address, "Valsad")
    return conn.execute("SELECT name FROM area WHERE id=%s", (aid,)).fetchone()[0] if aid else None


def test_vapi_is_the_fallback_town_a_named_neighbourhood_wins(vz2):
    assert place(vz2, "Plot 4, Opp. Gurukul, Vapi, Valsad") == "Vapi"
    assert place(vz2, "Plot 4, Chala, Vapi, Dist. Valsad") == "Chala"
    assert place(vz2, "Survey 9, Dungra, Vapi") == "Dungra"


def test_umargam_is_tehsil_context_not_an_area(vz2):
    assert place(vz2, "Near Sunder Van , Umargam") is None
    assert place(vz2, "Survey 4, Umbergaon Town, Umargam, Dist. Valsad") == "Umbergaon"


def test_taluka_labels_never_place(vz2):
    assert place(vz2, "Survey 9, Ta. Pardi, Dist. Valsad") is None
    assert place(vz2, "Survey 9, Pardi, Dist. Valsad") == "Pardi"
