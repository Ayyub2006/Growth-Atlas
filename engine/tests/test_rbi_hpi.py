from atlas_engine.reference.rbi_hpi import parse_hpi_export

TEXT = """House Price Index

Base Year : 2008-09 = 100

 Ahmedabad Bangalore All India
Q4.2008-09 100.00 100.00
Q3.2011-12 171.80 146.10 164.10
Q4.2012-13(P)\\*\\* 193.50 148.30 211.20

Base Year : 2022-23 = 100\\#

 Ahmedabad Gautam Buddha Nagar All India
Q1.2026-27(P)\\*\\* 118.83 103.08 117.49

Note: \\#The base year of HPI has changed
"""


def test_each_base_year_block_becomes_long_rows_and_blank_all_india_is_skipped():
    rows = parse_hpi_export(TEXT)
    pick = {(r["base_year"], r["quarter"], r["city"]): r for r in rows}
    assert pick[("2008-09", "Q4.2008-09", "Ahmedabad")]["index"] == 100.0
    assert ("2008-09", "Q4.2008-09", "All India") not in pick
    assert pick[("2008-09", "Q3.2011-12", "All India")]["index"] == 164.10
    assert pick[("2008-09", "Q4.2012-13", "Bangalore")]["provisional"] is True
    assert pick[("2022-23", "Q1.2026-27", "Gautam Buddha Nagar")]["index"] == 103.08
    assert pick[("2022-23", "Q1.2026-27", "All India")]["fiscal_year"] == "2026-27"


def test_a_row_with_the_wrong_number_of_values_is_rejected_loudly():
    import pytest

    with pytest.raises(ValueError):
        parse_hpi_export(
            "Base Year : 2008-09 = 100\n\n Ahmedabad Bangalore\nQ1.2009-10 1.0 2.0 3.0 4.0\n"
        )


def test_provisional_marker_without_backslashes_and_tab_separated_values():
    rows = parse_hpi_export(
        "Base Year : 2022-23 = 100\n\n Ahmedabad All India\nQ1.2026-27(P)**\t118.83\t117.49\n"
    )
    assert [(r["city"], r["index"], r["provisional"]) for r in rows] == [
        ("Ahmedabad", 118.83, True),
        ("All India", 117.49, True),
    ]
