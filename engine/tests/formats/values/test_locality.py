import random
import time
from pathlib import Path

import pytest
import yaml

from atlas_engine.formats.values.locality import Gazetteer, Locality, load_gazetteer, parse_locality

GAZETTEER_FILE = Path(__file__).resolve().parents[3] / "config" / "gazetteer" / "ahmedabad.yaml"


@pytest.fixture(scope="module")
def gz() -> Gazetteer:
    return load_gazetteer(GAZETTEER_FILE)


def test_the_curated_gazetteer_is_large_and_conflict_free(gz):
    assert len(gz.entries) >= 60
    keys = [e.key for e in gz.entries]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("Bopal", "bopal"),
        ("બોપલ", "bopal"),
        ("बोपल", "bopal"),
        ("BOPAL ", "bopal"),
        ("S.G. Highway", "sg_highway"),
        ("SG Highway, Ahmedabad", "sg_highway"),
        ("Sarkhej-Gandhinagar Highway", "sg_highway"),
        ("Prahladnagar", "prahlad_nagar"),
        ("3 BHK flat in Shela, Ahmedabad", "shela"),
        ("Bopal-Shela", "bopal_shela"),
        ("South Bopal", "south_bopal"),
        ("C.G. Road", "cg_road"),
        ("GIFT City", "gift_city"),
    ],
)
def test_known_localities_in_several_spellings_and_scripts(gz, text, key):
    result = parse_locality(text, gz)
    assert result.key == key and result.score >= 95, (text, result)


def test_the_longest_alias_wins_so_south_bopal_is_not_bopal(gz):
    assert parse_locality("flat in South Bopal", gz).key == "south_bopal"


def test_a_typo_matches_by_fuzzy_score_and_is_marked_as_such(gz):
    result = parse_locality("Prahladnagr", gz)
    assert result.key == "prahlad_nagar" and result.method == "fuzzy" and 90 <= result.score < 100


def test_two_equally_good_localities_are_ambiguous_not_guessed(gz):
    result = parse_locality("Sola Gota", gz)
    assert result.key is None and result.ambiguous and set(result.candidates) == {"sola", "gota"}


def test_unknown_places_return_no_match(gz):
    result = parse_locality("Mumbai Andheri", gz)
    assert result.key is None and not result.ambiguous and result.method == "none"


def test_fuzzy_candidates_within_three_points_are_ambiguous():
    small = Gazetteer.from_entries(
        [Locality("alpha", "Alpha", ("bopalbopalx",)), Locality("beta", "Beta", ("bopalbopaly",))]
    )
    result = parse_locality("bopalbopalz", small)
    assert result.key is None and result.ambiguous


def test_conflicting_aliases_are_rejected_at_load(tmp_path):
    bad = {
        "localities": [
            {"key": "a", "name": "A", "aliases": ["x"]},
            {"key": "b", "name": "B", "aliases": ["X"]},
        ]
    }
    path = tmp_path / "g.yaml"
    path.write_text(yaml.safe_dump(bad))
    with pytest.raises(ValueError, match="alias"):
        load_gazetteer(path)


def test_never_raises_and_stays_fast_on_hostile_input(gz):
    rng = random.Random(13)
    alphabet = "abcdefghijklmnopqrstuvwxyz .,-બોપલ"
    for _ in range(300):
        parse_locality("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 300))), gz)
    for text in ["bopal " * 40, "a" * 256, "-" * 256, "બ" * 200]:
        started = time.perf_counter()
        parse_locality(text, gz)
        assert time.perf_counter() - started < 0.1, text[:10]


@pytest.mark.parametrize("text", ["Bopal‑Shela", "Bopal–Shela", "Bopal‍Shela".replace("‍", " ")])
def test_unicode_dashes_are_treated_like_hyphens(gz, text):
    result = parse_locality(text, gz)
    assert result.key == "bopal_shela" and result.score == 100.0, text


def test_zero_width_joiners_do_not_break_matching(gz):
    assert parse_locality("Bo‍pal", gz).key == "bopal"
