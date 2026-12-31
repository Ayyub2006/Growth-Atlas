"""CSV and spreadsheet bodies to rows. Workbooks are read in a sandbox process."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from atlas_engine.formats.decode import decode_text
from atlas_engine.formats.sandbox import run_isolated

MAX_ROWS = 200_000
MAX_SHEETS = 100
SAMPLE_CHARS = 65536
MAX_FIELD_BYTES = 1 << 24
DELIMITERS = ",;\t|"
MAX_WORKBOOK_UNCOMPRESSED = 200_000_000
MAX_WORKBOOK_RATIO = 200

csv.field_size_limit(MAX_FIELD_BYTES)


@dataclass(frozen=True)
class Table:
    rows: list[dict[str, str]]
    dialect: str
    truncated: bool
    sheet: str | None = None


def _stringify(cell: Any) -> str:
    if cell is None:
        return ""
    if isinstance(cell, bool):
        return "true" if cell else "false"
    if isinstance(cell, float) and cell.is_integer():
        return str(int(cell))
    if isinstance(cell, datetime | date | time):
        return cell.isoformat()
    return str(cell)


def _delimiter(sample: str) -> str:
    lines = [line for line in sample.splitlines() if line.strip()][:20]
    best, best_score = ",", 0.0
    for delimiter in DELIMITERS:
        counts = [line.count(delimiter) for line in lines]
        if not counts or max(counts) == 0:
            continue
        mode = max(set(counts), key=counts.count)
        score = counts.count(mode) / len(counts) * (1 if mode >= 1 else 0)
        if mode >= 1 and score > best_score:
            best, best_score = delimiter, score
    return best


def _is_header(row: list[str]) -> bool:
    filled = [cell for cell in row if cell.strip()]
    if len(filled) < 2:
        return False
    return sum(
        1 for cell in filled if not cell.replace(".", "").replace(",", "").isdigit()
    ) * 2 >= len(filled)


def _unique_headers(row: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    headers = []
    for index, cell in enumerate(row, start=1):
        name = cell.strip() or f"col_{index}"
        seen[name] = seen.get(name, 0) + 1
        headers.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return headers


def _rows_to_table(
    rows: list[list[str]], dialect: str, truncated: bool, sheet: str | None
) -> Table:
    widths = [len(r) for r in rows[:30] if any(c.strip() for c in r)]
    modal = Counter(widths).most_common(1)[0][0] if widths else 0
    header_at = next(
        (i for i, row in enumerate(rows[:30]) if len(row) >= modal and _is_header(row)), None
    )
    if header_at is None:
        width = max((len(r) for r in rows), default=0)
        headers, data = [f"col_{i}" for i in range(1, width + 1)], rows
    else:
        headers, data = _unique_headers(rows[header_at]), rows[header_at + 1 :]
    return Table(
        [_row(headers, cells) for cells in data if any(c.strip() for c in cells)],
        dialect,
        truncated,
        sheet,
    )


def _row(headers: list[str], cells: list[str]) -> dict[str, str]:
    row = {name: (cells[i] if i < len(cells) else "") for i, name in enumerate(headers)}
    for extra_index in range(len(headers), len(cells)):
        row[f"col_{extra_index + 1}"] = cells[extra_index]
    return row


def parse_tabular(body: bytes, kind: str) -> Table:
    """Parse CSV text. Never raises: a reader error ends the table early and sets truncated."""
    text = decode_text(body, None).text
    delimiter = _delimiter(text[:SAMPLE_CHARS])
    rows: list[list[str]] = []
    truncated = False
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if len(rows) >= MAX_ROWS + 30:
                truncated = True
                break
            rows.append(row)
    except csv.Error:
        truncated = True
    table = _rows_to_table(rows, f"delimiter={delimiter!r}", truncated, None)
    if len(table.rows) > MAX_ROWS:
        return Table(table.rows[:MAX_ROWS], table.dialect, True, None)
    return table


def _check_workbook_archive(body: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        total = sum(i.file_size for i in archive.infolist())
        packed = sum(i.compress_size for i in archive.infolist()) or 1
        if total > MAX_WORKBOOK_UNCOMPRESSED or total > MAX_WORKBOOK_RATIO * packed:
            raise ValueError("workbook_refused")


def _read_workbook(body: bytes) -> list[tuple[str, list[list[str]], bool]]:
    """Runs in the sandbox process."""
    from python_calamine import CalamineWorkbook

    workbook = CalamineWorkbook.from_filelike(io.BytesIO(body))
    sheets = []
    for name in workbook.sheet_names[:MAX_SHEETS]:
        raw = workbook.get_sheet_by_name(name).to_python(skip_empty_area=False)
        truncated = len(raw) > MAX_ROWS + 30
        sheets.append(
            (name, [[_stringify(c) for c in row] for row in raw[: MAX_ROWS + 30]], truncated)
        )
    return sheets


async def parse_workbook(body: bytes, kind: str) -> list[Table]:
    if kind == "xlsx":
        _check_workbook_archive(body)
    sheets = await run_isolated(_read_workbook, body, timeout=60.0)
    return [_rows_to_table(rows, "workbook", truncated, name) for name, rows, truncated in sheets]


def table_to_ndjson(tables: list[Table]) -> str:
    lines = []
    for table in tables:
        for row in table.rows:
            payload = {"_sheet": table.sheet, **row} if table.sheet else row
            lines.append(json.dumps(payload, ensure_ascii=False))
    return "\n".join(lines)
