import random
import time
from decimal import Decimal as D

import pytest

from atlas_engine.formats.values.area import parse_area


def one(text, **kw):
    areas = parse_area(text, **kw)
    assert len(areas) == 1, (text, areas)
    return areas[0]


@pytest.mark.parametrize(
    ("text", "sqft"),
    [
        ("1200 sq ft", D(1200)),
        ("1,200 sqft", D(1200)),
        ("1200 Sq.Ft.", D(1200)),
        ("1200 sft", D(1200)),
        ("1200 square feet", D(1200)),
        ("133 sq yd", D(1197)),
        ("133 sq. yards", D(1197)),
        ("133 gaj", D(1197)),
        ("૧૩૩ વાર", D(1197)),
        ("250 sq m", D("2690.975")),
        ("10 sq. mtr", D("107.639")),
        ("250 sqm", D("2690.975")),
        ("10 guntha", D(10890)),
        ("1 acre", D(43560)),
        ("1 hectare", D(107639)),
        ("1.5 lakh sq ft", D(150000)),
        ("૧૨૦૦ sq ft", D(1200)),
    ],
)
def test_units_convert_to_sq_ft(text, sqft):
    assert one(text).sqft == sqft, text


def test_bigha_is_not_converted_without_a_configured_size():
    area = one("2 bigha")
    assert area.unit == "bigha" and area.value == D(2) and area.sqft is None
    assert "bigha_unconfigured" in area.notes


def test_bigha_converts_when_the_source_configures_its_size():
    assert one("2 bigha", bigha_sqft=D(1000)).sqft == D(2000)


def test_two_mentions_keep_their_own_kinds():
    areas = parse_area("1200 sq ft (carpet) 1500 sq ft (super built-up)")
    assert [(a.sqft, a.kind) for a in areas] == [
        (D(1200), "carpet"),
        (D(1500), "super_built_up"),
    ]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Carpet: 850 sq ft", "carpet"),
        ("850 sq ft carpet area", "carpet"),
        ("Built-up 1000 sq ft", "built_up"),
        ("1000 sq ft built up", "built_up"),
        ("Super built-up area 1500 sq ft", "super_built_up"),
        ("Plot area 200 sq yd", "plot"),
        ("850 sq ft", "unknown"),
    ],
)
def test_kind_is_taken_from_the_nearby_words(text, kind):
    assert parse_area(text)[0].kind == kind, text


def test_ranges_yield_a_low_and_a_high_mention():
    areas = parse_area("1200-1300 sq ft")
    assert [a.sqft for a in areas] == [D(1200), D(1300)]
    assert areas[0].notes == ("range_low",) and areas[1].notes == ("range_high",)


@pytest.mark.parametrize("text", ["", "no area here", "sq ft", "ft", "૧૨૦૦"])
def test_no_area_means_an_empty_list_not_an_error(text):
    assert parse_area(text) == []


def test_never_raises_and_stays_fast_on_hostile_input():
    rng = random.Random(5)
    alphabet = "0123456789,.- sqftydmguntha૧૨વાર/()acre"
    for _ in range(300):
        parse_area("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 300))))
    for text in ["1," * 128, "sq ft " * 40, "9 sq ft " * 32, "1-" * 120, "sq. " * 64]:
        started = time.perf_counter()
        parse_area(text)
        assert time.perf_counter() - started < 0.05, text[:20]


@pytest.mark.parametrize(
    ("text", "sqft"),
    [
        ("1200 ચોરસ વાર", D(10800)),
        ("133 ચો. વાર", D(1197)),
        ("૧૨૦૦ ચોરસ ફૂટ", D(1200)),
        ("850 ચો.ફૂટ", D(850)),
    ],
)
def test_gujarati_unit_words(text, sqft):
    assert one(text).sqft == sqft, text


def test_source_zero_area_is_null_sqft_with_a_flag():
    [area] = parse_area("0 sq ft")
    assert area.sqft is None and "source_zero" in area.notes


def test_zero_does_not_poison_a_real_area_next_to_it():
    zero, real = parse_area("carpet 0 sqft 1200 sqft")
    assert zero.sqft is None and real.sqft == 1200 and "source_zero" not in real.notes


def test_source_zero_area_value_is_null_too():
    [area] = parse_area("0 sq ft")
    assert area.value is None and area.sqft is None
