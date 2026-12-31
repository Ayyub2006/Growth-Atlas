import pytest
import yaml

from atlas_engine.geo.resolve import load_geo, resolve_geo

GEO = {
    "state_code": "GJ",
    "pin_prefixes": ["36", "37", "38", "39"],
    "districts": [
        {
            "id": "GJ-VADODARA",
            "name": "Vadodara",
            "aliases": ["VADO"],
            "talukas": [{"id": "GJ-VADODARA-SAVLI", "name": "Savli"}],
        },
        {
            "id": "GJ-BHARUCH",
            "name": "Bharuch",
            "aliases": ["BHAR", "VADO"],
            "talukas": [{"id": "GJ-BHARUCH-VAGRA", "name": "Vagra"}],
        },
        {
            "id": "GJ-AHMEDABAD",
            "name": "Ahmedabad",
            "aliases": ["AHME"],
            "talukas": [],
            "cities": [
                {"id": "GJ-AHMEDABAD-AMC", "name": "Ahmedabad City", "aliases": ["AMC", "Amdavad"]},
                {"id": "GJ-AHMEDABAD-SANAND", "name": "Sanand"},
            ],
        },
    ],
}


@pytest.fixture
def geo(tmp_path):
    path = tmp_path / "gj.yaml"
    path.write_text(yaml.safe_dump(GEO))
    return load_geo([path])


def test_consistent_signals_resolve_without_notes(geo):
    m = resolve_geo(
        geo,
        "GJ",
        district="Vadodara",
        dist_code="VADO",
        rera_district="VADODARA",
        taluka="Savli",
        pin="391520",
    )
    assert (m.district_id, m.taluka_id, m.pin, m.ok) == (
        "GJ-VADODARA",
        "GJ-VADODARA-SAVLI",
        "391520",
        True,
    )
    assert m.notes == ()


def test_case_space_and_small_typos_resolve(geo):
    assert resolve_geo(geo, "GJ", district=" vadodara ").district_id == "GJ-VADODARA"
    assert resolve_geo(geo, "GJ", district="Vadodra").district_id == "GJ-VADODARA"


def test_ambiguous_dist_code_is_settled_by_the_district_name(geo):
    m = resolve_geo(geo, "GJ", district="Bharuch", dist_code="VADO")
    assert m.district_id == "GJ-BHARUCH" and "geo:conflict" not in " ".join(m.notes)


def test_conflicting_signals_are_flagged_with_the_pair(geo):
    m = resolve_geo(geo, "GJ", district="Vadodara", rera_district="AHMEDABAD")
    assert m.district_id == "GJ-VADODARA" and "geo:conflict(name|rera)" in m.notes


def test_taluka_outside_the_district_is_unknown_not_guessed(geo):
    m = resolve_geo(geo, "GJ", district="Vadodara", taluka="Vagra")
    assert m.taluka_id is None and "taluka:unknown" in m.notes


@pytest.mark.parametrize(
    ("pin", "note"),
    [
        ("", "pin:blank"),
        (None, "pin:blank"),
        ("12345", "pin:invalid"),
        ("110001", "pin:prefix_mismatch"),
    ],
)
def test_pin_problems_are_flagged_and_the_row_stays_usable(geo, pin, note):
    m = resolve_geo(geo, "GJ", district="Vadodara", pin=pin)
    assert note in m.notes and m.district_id == "GJ-VADODARA" and m.ok
    assert (m.pin is None) == (note != "pin:prefix_mismatch")


def test_unknown_district_keeps_raw_and_is_not_ok(geo):
    m = resolve_geo(geo, "GJ", district="Atlantis")
    assert not m.ok and m.district_id is None and "district:unmapped" in m.notes


def test_unknown_state_is_not_ok_and_never_raises(geo):
    assert not resolve_geo(geo, "XX", district="Vadodara").ok


def test_country_is_always_india_and_city_is_resolved_inside_the_district(geo):
    m = resolve_geo(geo, "GJ", district="Ahmedabad", city="Amdavad")
    assert m.country == "IN" and m.city_id == "GJ-AHMEDABAD-AMC"
    assert (
        resolve_geo(geo, "GJ", district="Ahmedabad", city="ahmedabad city").city_id
        == "GJ-AHMEDABAD-AMC"
    )


def test_unknown_city_is_flagged_and_other_districts_cities_do_not_match(geo):
    m = resolve_geo(geo, "GJ", district="Vadodara", city="Sanand")
    assert m.city_id is None and "city:unknown" in m.notes and m.ok
