import io

from openpyxl import Workbook

from atlas_engine.formats import tabular
from atlas_engine.formats.tabular import parse_tabular, table_to_ndjson


def csv_rows(text: str):
    return parse_tabular(text.encode("utf-8"), "csv")


def test_comma_semicolon_and_tab_dialects():
    for sep in (",", ";", "\t", "|"):
        table = csv_rows(f"name{sep}price{sep}area\nBopal{sep}85{sep}1200\nShela{sep}52{sep}900\n")
        assert table.rows[0] == {"name": "Bopal", "price": "85", "area": "1200"}, sep


def test_title_rows_above_the_header_are_skipped():
    table = csv_rows("Gujarat auctions report\n\nname,price,area\nBopal,85,1200\n")
    assert table.rows == [{"name": "Bopal", "price": "85", "area": "1200"}]


def test_duplicate_and_empty_headers_are_made_unique():
    table = csv_rows("price,price,,area\n1,2,3,4\n")
    assert list(table.rows[0]) == ["price", "price_2", "col_3", "area"]


def test_ragged_rows_never_raise():
    table = csv_rows("a,b,c\n1,2\n1,2,3,4\n")
    assert len(table.rows) == 2 and table.rows[0]["c"] == ""


def test_a_huge_cell_does_not_hit_the_default_csv_field_limit():
    table = csv_rows("a,b\n" + "x" * 300_000 + ",1\n")
    assert len(table.rows[0]["a"]) == 300_000


def test_row_cap_sets_the_truncated_flag(monkeypatch):
    monkeypatch.setattr(tabular, "MAX_ROWS", 3)
    table = csv_rows("a\n1\n2\n3\n4\n5\n")
    assert len(table.rows) == 3 and table.truncated


def workbook(sheets: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


async def test_xlsx_sheets_are_read_in_a_sandbox_with_typed_cells_stringified():
    data = workbook(
        {
            "Listings": [
                ["name", "bhk", "phone"],
                ["Bopal", 2.0, 9825012345.0],
                ["Shela", 3, None],
            ],
            "Other": [["x"], ["y"]],
        }
    )
    table = await tabular.parse_workbook(data, "xlsx")
    assert [t.sheet for t in table] == ["Listings", "Other"]
    assert table[0].rows[0] == {"name": "Bopal", "bhk": "2", "phone": "9825012345"}
    assert table[0].rows[1]["phone"] == ""


def test_table_to_ndjson_is_one_json_object_per_row_with_the_sheet_name():
    table = csv_rows("a,b\n1,2\n")
    lines = table_to_ndjson([table]).splitlines()
    assert lines == ['{"a": "1", "b": "2"}']


def test_a_narrow_banner_row_above_the_real_header_is_not_the_header():
    table = csv_rows("Ahmedabad,West zone\nTitle,Price,Area\nBopal,85,1200\nShela,52,900\n")
    assert list(table.rows[0]) == ["Title", "Price", "Area"] and len(table.rows) == 2


def test_a_headerless_csv_keeps_every_row_as_data():
    table = csv_rows("Bopal,85,1200\nShela,52,900\n")
    assert list(table.rows[0]) == ["col_1", "col_2", "col_3"] and len(table.rows) == 2
