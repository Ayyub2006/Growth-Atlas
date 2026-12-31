from datetime import date
from decimal import Decimal

import pytest

from atlas_platform.normalise import area_to_sqft, normalise_name, parse_date, parse_price_inr


@pytest.mark.parametrize(
    "text,expected",
    [
        ("₹ 1.21 Cr", Decimal(12100000)),
        ("₹ 75 L", Decimal(7500000)),
        ("45,00,000", Decimal(4500000)),
        ("2.5 Lac", Decimal(250000)),
        ("1 crore", Decimal(10000000)),
        ("12100000.0", Decimal(12100000)),
    ],
)
def test_parse_price_inr(text, expected):
    assert parse_price_inr(text) == expected


@pytest.mark.parametrize("text", ["Price on request", "", None, "0", "₹ 0"])
def test_parse_price_inr_missing_or_zero_is_none(text):
    assert parse_price_inr(text) is None


@pytest.mark.parametrize(
    "value,unit,expected",
    [
        (Decimal(100), "Sq.Yd.", Decimal(900)),
        (Decimal(1), "Acre", Decimal(43560)),
        (Decimal(10), "Sq.Mt.", Decimal("107.639")),
        (Decimal(1350), "Sq.Ft.", Decimal(1350)),
        (Decimal(10), "sqm", Decimal("107.639")),
    ],
)
def test_area_to_sqft(value, unit, expected):
    assert area_to_sqft(value, unit) == expected


def test_area_unknown_unit_raises():
    with pytest.raises(ValueError, match="unknown area unit"):
        area_to_sqft(Decimal(1), "bigha")


def test_parse_date():
    assert parse_date("28/04/2023") == date(2023, 4, 28)
    assert parse_date("2027-04-30") == date(2027, 4, 30)
    assert parse_date("") is None
    assert parse_date("31/02/2023") is None


def test_normalise_name():
    assert normalise_name("  Sabar Kantha ") == "sabarkantha"
    assert normalise_name("RAJKOT") == "rajkot"
    assert normalise_name("Prahlad Nagar") == normalise_name("Prahladnagar")


def test_price_is_integral_without_exponent():
    from decimal import Decimal

    from atlas_platform.normalise import parse_price_inr

    value = parse_price_inr("₹ 1.21 Cr")
    assert value == Decimal(12100000)
    assert str(value) == "12100000"
    assert str(parse_price_inr("75 L")) == "7500000"
    assert str(parse_price_inr("7803000.0")) == "7803000"
    assert str(parse_price_inr("1.5")) == "1.5"
