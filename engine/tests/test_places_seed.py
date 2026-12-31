import pytest

from atlas_engine.places.seed import SeedError, dump_places, load_places

DOC = """
adjacent_cities: [[ahmedabad, gandhinagar]]
places:
  - {id: gj, name: Gujarat, kind: state}
  - {id: gj/ahmedabad, name: Ahmedabad, kind: city, parent: gj, aliases: [ahmedabad, "અમદાવાદ"]}
  - {id: gj/gandhinagar, name: Gandhinagar, kind: city, parent: gj, aliases: [gandhinagar]}
  - id: gj/gandhinagar/gift-city
    name: GIFT City
    kind: area
    parent: gj/gandhinagar
    aliases: [gift city, "Gujarat International Finance Tec-City"]
    listed_under: [gj/ahmedabad]
"""


def test_a_seed_document_gives_places_aliases_links_and_adjacent_city_groups(tmp_path):
    path = tmp_path / "p.yaml"
    path.write_text(DOC, encoding="utf-8")
    seed = load_places([path])
    assert [p.id for p in seed.places] == [
        "gj",
        "gj/ahmedabad",
        "gj/gandhinagar",
        "gj/gandhinagar/gift-city",
    ]
    assert {a.alias for a in seed.aliases if a.place_id == "gj/gandhinagar/gift-city"} >= {
        "gift city"
    }
    assert [(link.place_id, link.related_id) for link in seed.links] == [
        ("gj/gandhinagar/gift-city", "gj/ahmedabad")
    ]
    assert seed.adjacent == [{"gj/ahmedabad", "gj/gandhinagar"}]


@pytest.mark.parametrize(
    "bad",
    [
        "places:\n  - {id: gj/x, name: X, kind: area, parent: gj/missing}\n",
        "places:\n  - {id: gj, name: G, kind: state}\n  - {id: gj, name: G2, kind: state}\n",
        "places:\n  - {id: gj, name: G, kind: state}\n  - {id: gj/a, name: A, kind: area, parent: gj, aliases: [same]}\n  - {id: gj/b, name: B, kind: area, parent: gj, aliases: [same]}\n",
        "places:\n  - {id: gj, name: G, kind: planet}\n",
    ],
)
def test_broken_seed_files_are_refused_with_a_clear_error(tmp_path, bad):
    path = tmp_path / "p.yaml"
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(SeedError):
        load_places([path])


def test_dump_and_load_round_trip_keeps_places_aliases_and_links(tmp_path):
    path = tmp_path / "p.yaml"
    path.write_text(DOC, encoding="utf-8")
    seed = load_places([path])
    out = tmp_path / "out.yaml"
    out.write_text(dump_places(seed.places, seed.aliases, seed.links), encoding="utf-8")
    again = load_places([out])
    assert [p.id for p in again.places] == [p.id for p in seed.places]
    assert {(a.alias, a.place_id) for a in again.aliases} == {
        (a.alias, a.place_id) for a in seed.aliases
    }
    assert again.links == seed.links


def test_adjacent_city_groups_become_two_way_adjacent_links_and_a_curated_place_absorbs_a_colliding_gazetteer_entry():
    from atlas_engine.places.resolver import Alias, Place
    from atlas_engine.places.seed import adjacency_links, merge_gazetteer

    links = adjacency_links([{"gj/a", "gj/b"}])
    assert {(link.place_id, link.related_id, link.relation) for link in links} == {
        ("gj/a", "gj/b", "adjacent"),
        ("gj/b", "gj/a", "adjacent"),
    }

    curated_places = [Place("gj/gandhinagar/sargasan", "Sargasan", "area", "gj/gandhinagar")]
    curated_aliases = [Alias("sargasan", "gj/gandhinagar/sargasan")]
    g_places = [
        Place("gj/ahmedabad/sargasan", "Sargasan", "area", "gj/ahmedabad"),
        Place("gj/ahmedabad/bopal", "Bopal", "area", "gj/ahmedabad"),
    ]
    g_aliases = [
        Alias("sargasan", "gj/ahmedabad/sargasan"),
        Alias("સરગાસણ", "gj/ahmedabad/sargasan"),
        Alias("bopal", "gj/ahmedabad/bopal"),
    ]
    places, aliases = merge_gazetteer(curated_places, curated_aliases, g_places, g_aliases)
    assert [p.id for p in places] == ["gj/ahmedabad/bopal"]
    assert {(a.alias, a.place_id) for a in aliases} == {
        ("sargasan", "gj/gandhinagar/sargasan"),
        ("સરગાસણ", "gj/gandhinagar/sargasan"),
        ("bopal", "gj/ahmedabad/bopal"),
    }
