import json
from pathlib import Path

import pytest

from atlas_platform.name_key import find_name, match_name, review_candidates

VEC = json.loads((Path(__file__).resolve().parents[2] / "shared" / "name_key_vectors.json").read_text())["fold"]


@pytest.mark.parametrize("a,b,want", VEC)
def test_shared_vectors(a, b, want):
    assert match_name(a, b) == want
    assert match_name(b, a) == want


def test_find_links_variants_only_when_unambiguous():
    areas = ["Vadaj", "Kubernagar", "Bopal", "South Bopal"]
    assert find_name("Wadaj", areas, str) == ("Vadaj", "folded")
    assert find_name("Bopal", areas, str) == ("Bopal", "exact")
    assert find_name("Vastral", areas, str) is None
    assert find_name("Sola", ["Sali"], str) is None and review_candidates("Sola", ["Sali"], str) == ["Sali"]
