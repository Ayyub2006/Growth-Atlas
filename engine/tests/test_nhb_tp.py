from atlas_engine.reference.nhb_tp import parse_number, parse_numeric_rows

APPENDIX_II = """SL. IHL Outstanding 31st Mar 2025 IHL Outstanding 30th September 2025
State/UT Name
No.
HFCs PSBs PVBs Total HFCs PSBs PVBs Total
1 Uttar Pradesh 63,054 93,126 74,005 2,30,186 62,077 99,722 74,296 2,36,095
9 Himachal Pradesh 177 10,634 449 11,259 166 11,128 449 11,743
Jammu and
11 56 2,694 11,185 13,935 48 2,858 11,451 14,358
Kashmir
12 Ladakh - 81 462 543 - 97 484 581
North Total 2,08,933 3,86,060 3,12,319 9,07,312 2,11,767 4,09,143 3,16,101 9,37,011
"""
APPENDIX_IV = """State
Andaman and Nicobar Islands -- -- --
Gujarat 7,182.99 3,852.40 11,035.39
Ladakh - - -
Total 1,30,524.14 61,605.68 1,92,129.77
"""


def test_indian_grouped_numbers_decimals_and_dashes_parse_to_numbers_or_none():
    assert parse_number("2,30,186") == 230186 and parse_number("11,035.39") == 11035.39
    assert parse_number("-") is None and parse_number("--") is None and parse_number("0") == 0


def test_state_rows_give_name_serial_and_all_values_with_dashes_as_none():
    rows = {r["name"]: r for r in parse_numeric_rows(APPENDIX_II, 8)}
    up = rows["Uttar Pradesh"]
    assert up["serial"] == 1 and up["values"] == [
        63054,
        93126,
        74005,
        230186,
        62077,
        99722,
        74296,
        236095,
    ]
    assert rows["Ladakh"]["values"][0] is None and rows["Ladakh"]["values"][1] == 81
    assert rows["North Total"]["serial"] is None and rows["North Total"]["values"][3] == 907312


def test_a_name_wrapped_around_its_numbers_is_rebuilt():
    rows = {r["name"]: r for r in parse_numeric_rows(APPENDIX_II, 8)}
    assert (
        "Jammu and Kashmir" in rows
        and rows["Jammu and Kashmir"]["values"][3] == 13935
        and rows["Jammu and Kashmir"]["serial"] == 11
    )


def test_a_three_column_table_with_decimals_and_dash_placeholders():
    rows = {r["name"]: r for r in parse_numeric_rows(APPENDIX_IV, 3)}
    assert rows["Gujarat"]["values"] == [7182.99, 3852.40, 11035.39]
    assert rows["Andaman and Nicobar Islands"]["values"] == [None, None, None] and rows["Ladakh"][
        "values"
    ] == [None, None, None]
    assert rows["Total"]["values"][2] == 192129.77


def test_header_and_prose_lines_are_never_rows():
    assert (
        parse_numeric_rows(
            "Table 3.1: All India\n(Amount in ₹ crore)\nNote: Data is Provisional\n", 3
        )
        == []
    )


def test_table_header_words_never_become_part_of_the_first_rows_name():
    text = "Scheduled Commercial No. of Accounts Outstanding (Amt in ₹ crore)\nBanks Mar-21 Mar-25 Mar-21 Mar-25\nPublic Sector Banks 66,07,717 79,52,237 9,20,160 15,44,656\n"
    assert [r["name"] for r in parse_numeric_rows(text, 4)] == ["Public Sector Banks"]
    text = "Outstanding as on Percent Variation (Y-o-Y)\nParticulars\nMarch’23 March’24 March’25 2023-24 2024-25\nPaid up Capital 39,735 43,095 46,913 8.45 8.86\n"
    assert [r["name"] for r in parse_numeric_rows(text, 5)] == ["Paid up Capital"]
