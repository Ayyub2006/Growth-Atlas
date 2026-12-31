import io
import json

import openpyxl
import pytest

from atlas_engine.intake_tables import compare_tables, load_tables

ROWS = [
    {
        "property_id": "A1",
        "city": "Ahmedabad",
        "price_inr": 7803000.0,
        "bedrooms": None,
        "pin": "012345",
    },
    {"property_id": "A2", "city": "Surat", "price_inr": 4500000, "bedrooms": 2.0, "pin": "395007"},
]
BENCH = [{"city": "Ahmedabad", "locality": "Bopal", "rate_inr_sqft": 6500.0, "period": "Sep 2026"}]


def as_csv(rows) -> bytes:
    cols = list(rows[0])
    lines = [",".join(cols)] + [
        ",".join("" if r[c] is None else str(r[c]) for c in cols) for r in rows
    ]
    return "\n".join(lines).encode()


def as_json() -> bytes:
    return json.dumps(
        {
            "metadata": {"title": "t", "count": 2},
            "properties": ROWS,
            "benchmarks": BENCH,
            "city_summaries": {
                "Ahmedabad": {"listings": 1, "avg": 5.5},
                "Surat": {"listings": 1, "avg": 4.5},
            },
        }
    ).encode()


def as_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Properties"
    ws.append(list(ROWS[0]))
    for row in ROWS:
        ws.append(list(row.values()))
    ws2 = wb.create_sheet("Benchmark Rates")
    ws2.append(list(BENCH[0]))
    ws2.append(list(BENCH[0].values()))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_csv_becomes_one_table_of_strings():
    loaded = await load_tables(as_csv(ROWS), "x.csv")
    assert loaded.format == "csv" and list(loaded.tables) == ["main"]
    assert loaded.tables["main"][0]["pin"] == "012345"  # leading zero survives


@pytest.mark.asyncio
async def test_json_sections_become_tables_and_scalar_sections_are_reported():
    loaded = await load_tables(as_json(), "x.json")
    assert loaded.format == "json"
    assert {"properties", "benchmarks", "city_summaries"} <= set(loaded.tables)
    assert loaded.tables["properties"][0]["price_inr"] == "7803000"
    assert loaded.tables["properties"][0]["bedrooms"] == ""
    assert {r["_key"] for r in loaded.tables["city_summaries"]} == {"Ahmedabad", "Surat"}
    assert "metadata" in loaded.skipped


@pytest.mark.asyncio
async def test_xlsx_sheets_become_tables_with_canonical_numbers():
    loaded = await load_tables(as_xlsx(), "x.xlsx")
    assert loaded.format == "xlsx" and set(loaded.tables) == {
        "Master Properties",
        "Benchmark Rates",
    }
    assert loaded.tables["Master Properties"][0]["price_inr"] == "7803000"
    assert loaded.tables["Master Properties"][0]["pin"] == "012345"


@pytest.mark.asyncio
async def test_same_export_in_three_formats_has_parity():
    csv_t = (await load_tables(as_csv(ROWS), "x.csv")).tables["main"]
    json_t = (await load_tables(as_json(), "x.json")).tables["properties"]
    xlsx_t = (await load_tables(as_xlsx(), "x.xlsx")).tables["Master Properties"]
    for other in (json_t, xlsx_t):
        report = compare_tables(csv_t, other, key="property_id")
        assert report.ok, report


def test_compare_finds_missing_extra_and_changed_values():
    a = [{"id": "1", "v": "10"}, {"id": "2", "v": "20"}, {"id": "3", "v": "30"}]
    b = [{"id": "1", "v": "10.0"}, {"id": "2", "v": "21"}, {"id": "4", "v": "40"}]
    report = compare_tables(a, b, key="id")
    assert not report.ok
    assert report.only_a == ["3"] and report.only_b == ["4"]
    assert report.differences == {"v": 1} and report.examples["v"] == ("2", "20", "21")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body", [b"", b"\x00\x01\x02", b"[" * 5000, b'{"a": {"b": ' * 300, b"PK\x03\x04junk"]
)
async def test_hostile_input_never_raises(body):
    loaded = await load_tables(body, "x.bin")
    assert loaded.tables == {} or all(
        isinstance(r, dict) for rows in loaded.tables.values() for r in rows
    )


def test_float_noise_from_the_producer_is_not_a_difference_but_real_changes_are():
    a = [{"id": "1", "price": "11100000.000000002"}, {"id": "2", "price": "5000000"}]
    b = [{"id": "1", "price": "11100000"}, {"id": "2", "price": "5000001"}]
    report = compare_tables(a, b, key="id")
    assert report.differences == {"price": 1} and report.examples["price"][0] == "2"


def _zip(members: dict[str, bytes]) -> bytes:
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_a_flat_zip_of_files_is_read_but_an_archive_inside_an_archive_is_refused():
    flat = await load_tables(_zip({"a.csv": as_csv(ROWS), "b.json": as_json()}), "x.zip")
    assert "a.csv/main" in flat.tables and "b.json/properties" in flat.tables
    nested = await load_tables(_zip({"inner.zip": _zip({"a.csv": as_csv(ROWS)})}), "x.zip")
    assert nested.tables == {} and any("nested_archive_refused" in n for n in nested.notes)


@pytest.mark.asyncio
async def test_total_decompressed_bytes_across_an_archive_share_one_budget(monkeypatch):
    import atlas_engine.intake_tables as module

    monkeypatch.setattr(module, "MAX_TOTAL_BYTES", len(as_csv(ROWS)) * 2 + 10)
    body = _zip({f"p{i}.csv": as_csv(ROWS) for i in range(5)})
    loaded = await load_tables(body, "x.zip")
    assert loaded.tables == {} and any("refused" in n or "budget" in n for n in loaded.notes)
