from atlas_engine.places.discover import Observation, discover

ADJACENT = [{"gj/ahmedabad", "gj/gandhinagar"}]


def obs(city, name, n=1, source="houssed"):
    return [Observation(city, name, source) for _ in range(n)]


def test_an_area_seen_in_one_city_becomes_a_place_under_that_city_with_slug_and_spelling_aliases():
    found = discover(
        obs("gj/gandhinagar", "Kudasan", 3) + obs("gj/gandhinagar", "kudasan"), adjacent=ADJACENT
    )
    [place] = found.places
    assert (place.id, place.name, place.kind, place.parent_id) == (
        "gj/gandhinagar/kudasan",
        "Kudasan",
        "area",
        "gj/gandhinagar",
    )
    assert (
        {a.alias for a in found.aliases} == {"kudasan"} and found.links == [] and found.review == []
    )


def test_the_most_common_written_form_is_the_display_name():
    found = discover(
        obs("gj/gandhinagar", "GIFT City", 3)
        + obs("gj/gandhinagar", "Gift City", 1)
        + obs("gj/gandhinagar", "gift-city", 1),
        adjacent=ADJACENT,
    )
    assert found.places[0].name == "GIFT City" and found.places[0].id == "gj/gandhinagar/gift-city"
    assert {a.alias for a in found.aliases} == {"gift city"}


def test_an_area_filed_under_two_adjacent_cities_is_one_place_under_the_city_with_most_sightings_and_a_listed_under_link():
    found = discover(
        obs("gj/gandhinagar", "Adalaj", 5) + obs("gj/ahmedabad", "Adalaj", 2), adjacent=ADJACENT
    )
    [place] = found.places
    assert place.id == "gj/gandhinagar/adalaj"
    assert [(link.place_id, link.related_id, link.relation) for link in found.links] == [
        ("gj/gandhinagar/adalaj", "gj/ahmedabad", "listed_under")
    ]
    assert found.review[0].kind == "border_area" and found.review[0].name == "adalaj"


def test_the_same_name_in_two_far_apart_cities_stays_two_places_with_city_scoped_aliases():
    found = discover(
        obs("gj/ahmedabad", "Ram Nagar", 2) + obs("gj/surat", "Ram Nagar", 2), adjacent=ADJACENT
    )
    assert sorted(p.id for p in found.places) == ["gj/ahmedabad/ram-nagar", "gj/surat/ram-nagar"]
    assert {(a.place_id, a.scope_id) for a in found.aliases} == {
        ("gj/ahmedabad/ram-nagar", "gj/ahmedabad"),
        ("gj/surat/ram-nagar", "gj/surat"),
    }
    assert found.review[0].kind == "same_name_far_cities"


def test_city_names_generic_words_and_already_known_areas_are_not_created():
    found = discover(
        obs("gj/gandhinagar", "Gandhinagar", 4) + obs("gj/gandhinagar", "Ahmedabad") + obs("gj/gandhinagar", "Sector") + obs("gj/gandhinagar", "Known Area") + obs("gj/gandhinagar", "x"),
        adjacent=ADJACENT, city_names={"gandhinagar", "ahmedabad"}, known={("gj/gandhinagar", "known area")},
    )  # fmt: skip
    assert found.places == []


def test_sources_seen_are_recorded_per_place():
    found = discover(
        obs("gj/gandhinagar", "Raysan", 1, "houssed")
        + obs("gj/gandhinagar", "Raysan", 1, "magicbricks"),
        adjacent=ADJACENT,
    )
    assert found.sources["gj/gandhinagar/raysan"] == ["houssed", "magicbricks"]


def test_address_strings_are_not_places():
    from atlas_engine.places.discover import looks_like_address

    for text in (
        "Behind Old Narol Court, Narol",
        "Block No 476, Atladara",
        "Beside City Pulse Cinema, Kudasan",
        "Nr. Shital Police Chowki",
        "Plot No 12",
        "TP-44 FP-16 Jahangirabad",
        "B/S. Avadh Lake City",
    ):
        assert looks_like_address(text), text
    for text in (
        "Sargasan",
        "Anand Nagar Prahlad Nagar",
        "100 Feet Road",
        "GIFT City",
        "Vaishnodevi Circle",
    ):
        assert not looks_like_address(text), text


def test_a_name_seen_once_in_free_text_is_dropped_but_one_from_a_site_area_page_or_seen_twice_is_kept():
    once = [Observation("gj/surat", "Lonely Colony", "squareyards")]
    twice = [Observation("gj/surat", "Twice Colony", "squareyards")] * 2
    strong = [Observation("gj/surat", "Page Area", "houssed", strong=True)]
    found = discover(once + twice + strong, adjacent=ADJACENT, min_count=2)
    assert sorted(p.name for p in found.places) == ["Page Area", "Twice Colony"]


def test_an_authoritative_source_outweighs_many_sightings_from_a_noisy_one_when_choosing_the_parent_city():
    noisy = [Observation("gj/ahmedabad", "Khatraj", "squareyards") for _ in range(6)]
    authoritative = [Observation("gj/gandhinagar", "Khatraj", "rera", strong=True, weight=10)]
    found = discover(noisy + authoritative, adjacent=ADJACENT, min_count=2)
    [place] = found.places
    assert place.id == "gj/gandhinagar/khatraj"
    assert [(link.place_id, link.related_id) for link in found.links] == [
        ("gj/gandhinagar/khatraj", "gj/ahmedabad")
    ]


def test_minimum_sightings_count_listings_not_weights():
    one_heavy = [Observation("gj/surat", "Lonely Colony", "squareyards", weight=50)]
    assert discover(one_heavy, adjacent=ADJACENT, min_count=2).places == []
