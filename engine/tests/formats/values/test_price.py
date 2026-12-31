import random
import time
from decimal import Decimal as D

import pytest

from atlas_engine.formats.values.price import parse_price

TOTALS = [
    ("₹ 85 Lakh", D(8500000), 1.0),
    ("85 Lakh", D(8500000), 0.9),
    ("85 L", D(8500000), 0.9),
    ("85L", D(8500000), 0.9),
    ("85 Lac", D(8500000), 0.9),
    ("85 Lacs", D(8500000), 0.9),
    ("₹85 lakhs", D(8500000), 1.0),
    ("1.2 Cr", D(12000000), 0.9),
    ("1.2 Crore", D(12000000), 0.9),
    ("₹ 1.25 Cr.", D(12500000), 1.0),
    ("2 Cr", D(20000000), 0.9),
    ("₹1,25,00,000", D(12500000), 0.9),
    ("Rs. 85,00,000", D(8500000), 0.9),
    ("85,00,000", D(8500000), 0.6),
    ("૮૫ લાખ", D(8500000), 0.9),
    ("८५ लाख", D(8500000), 0.9),
    ("₹ 1 કરોડ", D(10000000), 1.0),
    ("₹ 0.85 Cr", D(8500000), 1.0),
    ("₹ 85 Lakh (negotiable)", D(8500000), 1.0),
    ("85 lakh + registration", D(8500000), 0.9),
    ("₹ 10 Lakh", D(1000000), 1.0),
    ("₹ 500 Cr", D(5000000000), 1.0),
]


@pytest.mark.parametrize(("text", "total", "confidence"), TOTALS)
def test_total_prices(text, total, confidence):
    result = parse_price(text)
    assert result.ok and result.basis == "total", text
    assert result.total_inr == total and result.confidence == confidence, text
    assert result.low is None and result.high is None


RANGES = [
    ("85-90 Lakh", D(8500000), D(9000000)),
    ("85 - 90 L", D(8500000), D(9000000)),
    ("₹ 85 L - ₹ 90 L", D(8500000), D(9000000)),
    ("1.2 to 1.5 Cr", D(12000000), D(15000000)),
    ("₹85 Lac – ₹95 Lac", D(8500000), D(9500000)),
]


@pytest.mark.parametrize(("text", "low", "high"), RANGES)
def test_ranges_never_collapse_to_a_midpoint(text, low, high):
    result = parse_price(text)
    assert result.ok and result.low == low and result.high == high, text
    assert result.total_inr is None


@pytest.mark.parametrize(
    "text", ["Price on request", "Call for price", "price on application", "POA"]
)
def test_price_on_request_is_a_valid_non_price(text):
    result = parse_price(text)
    assert result.ok and result.basis == "on_request" and result.total_inr is None
    assert result.confidence == 1.0


PER_SQFT = [
    ("₹ 6,500/sq ft", D(6500), 1.0),
    ("6500 per sq ft", D(6500), 0.9),
    ("₹ 5,400 /sq yd", D(600), 1.0),
    ("₹ 6500 psf", D(6500), 1.0),
    ("₹ 64,583 per sq m", D(6000), 1.0),
]


@pytest.mark.parametrize(("text", "per_sqft", "confidence"), PER_SQFT)
def test_per_unit_rates_are_converted_to_per_sq_ft(text, per_sqft, confidence):
    result = parse_price(text)
    assert result.ok and result.basis == "per_sqft" and result.total_inr is None, text
    assert abs(result.per_sqft_inr - per_sqft) <= D(1), text
    assert result.confidence == confidence, text


def test_lower_bound_phrases_are_noted_not_ignored():
    result = parse_price("₹1.5Cr onwards")
    assert result.total_inr == D(15000000) and "lower_bound" in result.notes


def test_a_bare_small_number_is_not_a_price_without_a_unit():
    result = parse_price("85")
    assert not result.ok and result.total_inr is None and "unit_missing" in result.notes


def test_the_source_can_declare_a_default_unit_at_lower_confidence():
    result = parse_price("85", default_unit="lakh")
    assert result.total_inr == D(8500000) and result.confidence == 0.6
    assert "default_unit" in result.notes


def test_implausible_totals_keep_the_value_but_drop_confidence_and_flag_review():
    result = parse_price("₹ 9999 Cr")
    assert result.total_inr == D(99990000000) and result.confidence == 0.3
    assert "implausible_total" in result.notes


def test_a_redacted_value_is_an_issue_not_a_parse_failure():
    result = parse_price("[REDACTED:phone]")
    assert not result.ok and "redacted_value" in result.notes and result.total_inr is None


@pytest.mark.parametrize("text", ["", "abc", "   ", "₹", "lakh", "Call me", "TBD soon"])
def test_text_without_a_number_never_raises_and_is_not_ok(text):
    result = parse_price(text)
    assert not result.ok and result.total_inr is None and result.notes


def test_never_raises_on_random_unicode_and_stays_fast_on_hostile_input():
    rng = random.Random(3)
    alphabet = "0123456789,.-₹ LakhCrsq ftper/૮૫लाख abc[]():"
    for _ in range(300):
        parse_price("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 300))))
    hostile = ["1," * 128, "sq ft " * 40, "9" * 250, "₹ " * 120 + "1", "1-" * 120, "/ " * 128]
    for text in hostile:
        started = time.perf_counter()
        parse_price(text)
        assert time.perf_counter() - started < 0.05, text[:20]


def test_arabic_indic_digits_are_understood():
    assert parse_price("۸۵ lakh").total_inr == D(8500000)


def test_a_total_with_a_per_sqft_note_keeps_both_values():
    result = parse_price("₹ 1.25 Cr (₹ 10,416/sq ft)")
    assert result.ok and result.basis == "total" and result.total_inr == D(12500000)
    assert result.per_sqft_inr == D(10416) and "rate_also_present" in result.notes


def test_a_rate_beside_a_bhk_count_is_still_a_rate():
    result = parse_price("3 BHK ₹ 6,500/sq ft")
    assert result.basis == "per_sqft" and result.per_sqft_inr == D(6500)


def test_the_price_amount_is_the_one_with_a_unit_not_the_first_number():
    result = parse_price("2 BHK ₹ 65 L")
    assert result.ok and result.total_inr == D(6500000)


def test_a_rate_and_a_range_together():
    result = parse_price("85-90 Lakh (₹ 7,000 psf)")
    assert result.low == D(8500000) and result.per_sqft_inr == D(7000)


@pytest.mark.parametrize("text", ["0 lakh", "₹ 0 Cr", "0"])
def test_source_zero_price_is_null_with_a_flag_never_zero(text):
    result = parse_price(text, default_unit="inr")
    assert result.total_inr is None and result.low is None and result.high is None
    assert "source_zero" in result.notes and not result.ok


def test_numeric_zero_is_null_with_source_zero():
    from atlas_engine.formats.values.price import numeric_price

    result = numeric_price("0", D(0))
    assert result.total_inr is None and "source_zero" in result.notes and not result.ok


@pytest.mark.parametrize("value", ["", "   ", None])
def test_blank_price_is_flagged_missing(value):
    result = parse_price(value)
    assert result.total_inr is None and "missing" in result.notes and not result.ok


def test_garbage_price_is_not_missing_just_unparsed():
    result = parse_price("call for details")
    assert "missing" not in result.notes and not result.ok or result.total_inr is None


def test_a_rupee_default_unit_reads_plain_rent_amounts_and_never_overrides_an_explicit_unit():
    plain = parse_price("₹25,000", default_unit="rupee")
    assert plain.ok and plain.total_inr == 25000
    assert (
        parse_price("₹ 1.1 Lac", default_unit="rupee").total_inr == 110000
    )  # the written unit wins
    assert parse_price("Call for Price", default_unit="rupee").basis == "on_request"
    assert not parse_price("₹25,000").ok  # without the default a bare amount stays ambiguous


def test_rent_amounts_in_plain_rupees_are_plausible_monthly_rents_not_flagged_as_implausible_totals():
    rent = parse_price("₹ 27,000", default_unit="rupee")
    assert (
        rent.total_inr == 27000 and "implausible_total" not in rent.notes and rent.confidence >= 0.9
    )
    assert "implausible_total" not in parse_price("₹ 75,000 - ₹ 90,000", default_unit="rupee").notes


def test_the_rent_range_still_rejects_absurd_amounts_and_sale_prices_keep_the_sale_range():
    assert "implausible_total" in parse_price("₹ 40", default_unit="rupee").notes
    assert "implausible_total" in parse_price("₹ 900000000", default_unit="rupee").notes
    assert not parse_price(
        "₹ 27,000"
    ).ok  # no unit declared: refused as before, never guessed as rent or sale


def test_a_sale_price_written_in_lakh_on_a_rent_source_is_flagged_not_accepted_as_a_rent():
    assert "implausible_total" in parse_price("₹ 45 L", default_unit="rupee").notes
    assert "implausible_total" not in parse_price("₹ 1.5 L", default_unit="rupee").notes
