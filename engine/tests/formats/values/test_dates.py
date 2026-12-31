import random
import time
from datetime import UTC, date, datetime

import pytest

from atlas_engine.formats.values.dates import parse_date

BASE = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
D = date


@pytest.mark.parametrize(
    "text",
    [
        "20/11/2026",
        "20-11-2026",
        "20.11.2026",
        "2026-11-20",
        "20-Nov-2026",
        "20 Nov 2026",
        "November 20, 2026",
        "20th November 2026",
        "20 નવેમ્બર 2026",
        "20 नवंबर 2026",
    ],
)
def test_full_dates_in_many_formats_and_scripts(text):
    result = parse_date(text, BASE)
    assert result.ok and result.value == D(2026, 11, 20) and result.granularity == "day", text


def test_day_month_year_order_is_assumed_for_ambiguous_numeric_dates():
    assert parse_date("04/05/2026", BASE).value == D(2026, 5, 4)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2 days ago", D(2026, 11, 18)),
        ("posted 5 days ago", D(2026, 11, 15)),
        ("today", D(2026, 11, 20)),
        ("Posted today", D(2026, 11, 20)),
        ("yesterday", D(2026, 11, 19)),
        ("1 week ago", D(2026, 11, 13)),
        ("3 months ago", D(2026, 8, 20)),
        ("a month ago", D(2026, 10, 20)),
        ("1 year ago", D(2025, 11, 20)),
        ("just now", D(2026, 11, 20)),
        ("5 hours ago", D(2026, 11, 20)),
    ],
)
def test_relative_dates_resolve_against_the_observation_time_not_today(text, expected):
    result = parse_date(text, BASE)
    assert result.ok and result.value == expected and result.granularity == "day", text


def test_relative_dates_replay_months_later_still_resolve_to_the_same_day():
    replay_base = datetime(2027, 6, 1, tzinfo=UTC)
    assert parse_date("2 days ago", replay_base).value == D(2027, 5, 30)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Dec 2027", D(2027, 12, 1)),
        ("December 2027", D(2027, 12, 1)),
        ("Possession: Dec 2027", D(2027, 12, 1)),
        ("12/2027", D(2027, 12, 1)),
        ("Ready by March 2028", D(2028, 3, 1)),
    ],
)
def test_month_year_never_invents_a_day(text, expected):
    result = parse_date(text, BASE)
    assert result.ok and result.value == expected and result.granularity == "month", text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Q4 2027", D(2027, 10, 1)),
        ("Oct-Dec 2027", D(2027, 10, 1)),
        ("Jan - Mar 2028", D(2028, 1, 1)),
    ],
)
def test_quarters_are_marked_as_quarters(text, expected):
    result = parse_date(text, BASE)
    assert result.ok and result.value == expected and result.granularity == "quarter", text


@pytest.mark.parametrize("text", ["32/13/2026", "20 Nov", "garbage", "", "00/00/0000", "2026"])
def test_incomplete_or_invalid_dates_are_not_ok_and_never_guessed(text):
    result = parse_date(text, BASE)
    assert not result.ok and result.value is None and result.notes, text


def test_an_implausible_year_keeps_the_date_at_low_confidence():
    result = parse_date("20/11/1850", BASE)
    assert result.ok and result.confidence == 0.3 and "implausible_year" in result.notes


def test_never_raises_and_stays_fast_on_hostile_input():
    rng = random.Random(11)
    alphabet = "0123456789/-. ,:agoMNovDecQ૨૦નવે"
    started = time.perf_counter()
    for _ in range(200):
        parse_date("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 100))), BASE)
    assert time.perf_counter() - started < 5
    for text in ["1/" * 40, "ago " * 20, "0" * 200, "Nov " * 30]:
        t = time.perf_counter()
        parse_date(text, BASE)
        assert time.perf_counter() - t < 0.5, text[:10]


B2 = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2 दिन पहले", D(2026, 1, 8)),
        ("2 દિવસ પહેલા", D(2026, 1, 8)),
        ("૨ દિવસ પહેલા", D(2026, 1, 8)),
        ("1 सप्ताह पहले", D(2026, 1, 3)),
        ("आज", D(2026, 1, 10)),
        ("આજે", D(2026, 1, 10)),
        ("ગઈકાલે", D(2026, 1, 9)),
    ],
)
def test_hindi_and_gujarati_relative_dates_use_the_observation_time(text, expected):
    result = parse_date(text, B2)
    assert result.ok and result.value == expected and "relative" in result.notes, text


@pytest.mark.parametrize("text", ["कल", "कल से", "3 days ago ish", "ago"])
def test_unresolvable_relative_text_is_never_sent_to_the_wall_clock_parser(text):
    result = parse_date(text, B2)
    assert not result.ok or "relative" in result.notes
    if not result.ok:
        assert "relative_unresolved" in result.notes


def test_a_swapped_day_and_month_is_flagged_and_downgraded():
    result = parse_date("11/20/2026", BASE)
    assert result.ok and result.value == D(2026, 11, 20)
    assert result.confidence == 0.9 and "day_month_swapped" in result.notes
