from decimal import Decimal

import pytest

from atlas_engine.formats.values.numbers import digits_to_ascii, parse_number


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("૧૨૩૪૫૬૭૮૯૦", "1234567890"),
        ("१२३४५६७८९०", "1234567890"),
        ("１２３", "123"),
        ("mixed ૮૫ and 85", "mixed 85 and 85"),
    ],
)
def test_digits_to_ascii(text, expected):
    assert digits_to_ascii(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("85", Decimal(85)),
        ("1,25,00,000", Decimal(12500000)),
        ("1,250.50", Decimal("1250.50")),
        ("12,50,000", Decimal(1250000)),
        ("0.85", Decimal("0.85")),
        ("૧,૨૫,૦૦,૦૦૦", Decimal(12500000)),
        ("  7 ", Decimal(7)),
    ],
)
def test_parse_number_accepts_indian_and_western_grouping(text, expected):
    result = parse_number(text)
    assert result.ok and result.value == expected


@pytest.mark.parametrize("text", ["", "abc", "1.25.000", "1,,2", "--", "1e", "₹"])
def test_parse_number_rejects_ambiguous_or_missing_numbers_without_raising(text):
    result = parse_number(text)
    assert not result.ok and result.value is None and result.notes


@pytest.mark.parametrize(
    ("text", "expected"),
    [("۱۲۳", "123"), ("٤٥٦", "456"), ("৯৮", "98"), ("mixed ٨٥ and 85", "mixed 85 and 85")],
)
def test_every_unicode_decimal_digit_script_maps_to_ascii(text, expected):
    assert digits_to_ascii(text) == expected


def test_to_decimal_rejects_exponent_forms_and_non_numbers():
    from atlas_engine.formats.values.common import to_decimal

    for text in ("1E+999999999", "1e5", "Infinity", "NaN", "1_000", "--5"):
        assert to_decimal(text) is None
    assert to_decimal("1,25,000.50") is not None
