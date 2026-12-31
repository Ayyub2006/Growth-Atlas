import random
from decimal import Decimal as D

import pytest

from atlas_engine.formats.values.bhk import parse_bhk


@pytest.mark.parametrize(
    ("text", "rooms", "kind"),
    [
        ("3 BHK", D(3), "bhk"),
        ("3BHK", D(3), "bhk"),
        ("2.5 BHK", D("2.5"), "bhk"),
        ("3 Bedroom", D(3), "bhk"),
        ("3 BR apartment", D(3), "bhk"),
        ("4 BHK Villa", D(4), "bhk"),
        ("3 Bed 2 Bath", D(3), "bhk"),
        ("૩ BHK", D(3), "bhk"),
        ("1 RK", D(1), "rk"),
        ("Studio Apartment", None, "studio"),
        ("Residential Plot", None, "plot"),
        ("Farm land", None, "plot"),
    ],
)
def test_bhk_forms(text, rooms, kind):
    result = parse_bhk(text)
    assert result.ok and result.rooms == rooms and result.kind == kind, text


def test_a_list_of_options_is_kept_and_rooms_stays_unset():
    result = parse_bhk("2, 3 BHK")
    assert result.options == (D(2), D(3)) and result.rooms is None and result.ok


def test_implausible_room_counts_are_flagged():
    result = parse_bhk("25 BHK")
    assert (
        result.rooms == D(25) and result.confidence == 0.3 and "implausible_rooms" in result.notes
    )


@pytest.mark.parametrize("text", ["", "garbage", "BHK", "nothing here"])
def test_unknown_text_is_not_ok_and_never_raises(text):
    result = parse_bhk(text)
    assert not result.ok and result.rooms is None and result.kind == "unknown"


def test_never_raises_on_random_input():
    rng = random.Random(9)
    alphabet = "0123456789.,BHKRSbedroomstudioplot૩ \t"
    for _ in range(300):
        parse_bhk("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 300))))
