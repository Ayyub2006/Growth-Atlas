from atlas_engine.reference.html_tables import extract_tables, to_long_rows

HTML = """<html><body><h1>Property rates in Ahmedabad</h1>
<h2>Top micro markets</h2><table><tr><th>Micro Market</th><th>Rate (₹/Sq.Ft)</th><th>Change %</th></tr>
<tr><td>Sanand1</td><td>4,850</td><td>-10.1</td></tr><tr><td>Bopal</td><td>6,200</td><td>2.5</td></tr></table>
<h3>By type</h3><table><tr><td>Type</td><td>Rate</td></tr><tr><td>Shop</td><td>15,550</td></tr></table>
<table><tr><th>Quarter</th></tr></table></body></html>"""


def test_tables_keep_their_nearest_heading_headers_and_rows():
    tables = extract_tables(HTML)
    assert [t.title for t in tables] == [
        "Top micro markets",
        "By type",
        "By type",
    ]  # an untitled table inherits the last heading
    assert tables[0].headers == ["Micro Market", "Rate (₹/Sq.Ft)", "Change %"]
    assert tables[0].rows == [["Sanand1", "4,850", "-10.1"], ["Bopal", "6,200", "2.5"]]
    assert tables[1].headers == ["Type", "Rate"] and tables[1].rows == [["Shop", "15,550"]]


def test_long_rows_pair_every_value_with_its_column_and_row():
    rows = to_long_rows(extract_tables(HTML))
    assert {
        "table_index": 0,
        "table_title": "Top micro markets",
        "row_number": 2,
        "column": "Rate (₹/Sq.Ft)",
        "value": "6,200",
    } in rows
    assert all(
        set(r) == {"table_index", "table_title", "row_number", "column", "value"} for r in rows
    )
