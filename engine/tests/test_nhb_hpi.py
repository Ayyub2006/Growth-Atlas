from atlas_engine.reference.nhb_hpi import parse_annexure_iii, validate_rows

PAGE_TEXT = """Annual Report 2024-25
ANNEXURE III
CITY-WISE HPI @ ASSESSMENT PRICES TILL QUARTER JAN-MARCH 2025
Four Quarter MA Index @ Assessment
Q-o-Q Y-o-Y
Price
S.
No. Q4 Q1 Q2 Q3 Q4 Jun-24 Sep-24 Dec-24 Mar-25 Mar-25
Name of City Vs. Mar- Vs. Jun- Vs. Sep- Vs. Dec- Vs. Mar-
FY24 FY25 FY25 FY25 FY25 24 24 24 24 24
Mar- Jun- Sep- Dec- Mar-
24 24 24 24 25 Change Change Change Change Change
1 Ahmedabad 203 205 210 213 215 1.3 2.2 1.3 1.2 6.1
2 Bengaluru 143 148 152 156 162 3.5 2.4 2.9 3.7 13.1
6 Bidhan Nagar
121 125 130 132 135 3.3 4.0 1.5 2.3 11.6
35 New Town Kolkata 149 153 156 155 153 2.4 2.0 -0.5 -0.9 3.0
40 Pune 129 131 132 135 137 1.5 0.8 2.3 1.5 6.2
8 Chandigarh (Tricity) 154 156 166 167 171 1.2 6.4 0.6 2.7 11.2
"""


def test_rows_are_read_even_when_a_city_name_and_its_numbers_wrap_onto_two_lines():
    rows = parse_annexure_iii(PAGE_TEXT)
    by_city = {r["city"]: r for r in rows}
    assert list(by_city) == [
        "Ahmedabad",
        "Bengaluru",
        "Bidhan Nagar",
        "New Town Kolkata",
        "Pune",
        "Chandigarh (Tricity)",
    ]
    assert (
        by_city["Ahmedabad"]["index_mar24"] == 203
        and by_city["Ahmedabad"]["index_mar25"] == 215
        and by_city["Ahmedabad"]["yoy_pct_mar25"] == 6.1
    )
    assert (
        by_city["New Town Kolkata"]["qoq_pct_dec24"] == -0.5
        and by_city["Bidhan Nagar"]["serial"] == 6
    )


def test_validation_flags_a_row_whose_yoy_disagrees_with_its_own_indices():
    rows = parse_annexure_iii(PAGE_TEXT)
    assert validate_rows(rows) == []
    rows[0] = {**rows[0], "yoy_pct_mar25": 16.1}  # a mis-read digit
    problems = validate_rows(rows)
    assert len(problems) == 1 and "Ahmedabad" in problems[0]
