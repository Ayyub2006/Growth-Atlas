from datetime import date

import pytest

from atlas_engine.formats.values.periods import parse_period

TODAY = date(2026, 11, 24)


@pytest.mark.parametrize(
    ("text", "label", "start", "end"),
    [
        ("Q1.2026-27", "Q1.2026-27", date(2026, 4, 1), date(2026, 6, 30)),
        ("Q4 FY25", "Q4.2024-25", date(2025, 1, 1), date(2025, 3, 31)),
        ("Q3FY2024-25", "Q3.2024-25", date(2024, 10, 1), date(2024, 12, 31)),
        ("Mar-2025", "2025-03", date(2025, 3, 1), date(2025, 3, 31)),
        ("March 2025", "2025-03", date(2025, 3, 1), date(2025, 3, 31)),
        ("Mar-25", "2025-03", date(2025, 3, 1), date(2025, 3, 31)),
        ("2025-03", "2025-03", date(2025, 3, 1), date(2025, 3, 31)),
        ("Feb-2024", "2024-02", date(2024, 2, 1), date(2024, 2, 29)),
        ("FY2024-25", "FY2024-25", date(2024, 4, 1), date(2025, 3, 31)),
        ("2024-25", "FY2024-25", date(2024, 4, 1), date(2025, 3, 31)),
        ("FY25", "FY2024-25", date(2024, 4, 1), date(2025, 3, 31)),
        ("31/03/2025", "2025-03-31", date(2025, 3, 31), date(2025, 3, 31)),
        ("2025-03-31", "2025-03-31", date(2025, 3, 31), date(2025, 3, 31)),
        ("2025", "2025", date(2025, 1, 1), date(2025, 12, 31)),
        ("Jan-Mar 2025", "2025-Q1", date(2025, 1, 1), date(2025, 3, 31)),
    ],
)
def test_period_forms(text, label, start, end):
    result = parse_period(text, today=TODAY)
    assert (result.label, result.start, result.end, result.ok) == (label, start, end, True)
    assert result.provisional is False


@pytest.mark.parametrize(
    "text", ["Q1.2026-27 (P)", "Mar-2025 provisional", "FY2025-26 RE", "2024-25 (AE)", "Mar-25 P"]
)
def test_provisional_markers_set_the_flag_and_the_label_stays_clean(text):
    result = parse_period(text, today=TODAY)
    assert result.ok and result.provisional is True and "(" not in result.label


def test_bare_quarter_with_a_calendar_year_is_flagged_ambiguous():
    result = parse_period("Q1 2026", today=TODAY)
    assert result.ok and "calendar_or_fy_ambiguous" in result.notes and result.confidence < 1.0


def test_unicode_digits_are_accepted():
    assert parse_period("Mar-२०२५", today=TODAY).label == "2025-03"


@pytest.mark.parametrize(
    "text", ["", None, 0, "soon", "Q5.2026-27", "Mar-1850", "Mar-2099", "13/13/2025", "x" * 5000]
)
def test_bad_input_is_not_ok_never_raises_and_keeps_raw(text):
    result = parse_period(text, today=TODAY)
    assert not result.ok and result.raw is not None and result.start is None


@pytest.mark.parametrize("text", ["decade 2025", "marginal 24", "mayhem 2025", "junkyard 2024"])
def test_words_that_merely_start_like_a_month_are_not_months(text):
    assert not parse_period(text, today=TODAY).ok
