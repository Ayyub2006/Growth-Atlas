"""One extractor from any supported file to named tables of string rows, and a parity check between formats.

CSV, XLSX (every sheet), JSON (every record list and every keyed section), NDJSON and archives of those all come
out in the same canonical string form, so the same export in any format gives the same rows. Total: never raises.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

from atlas_engine.formats.containers import MAX_BYTES, unwrap
from atlas_engine.formats.decode import decode_text
from atlas_engine.formats.jsonlike import parse_json
from atlas_engine.formats.sniff import sniff
from atlas_engine.formats.tabular import MAX_ROWS, _stringify, parse_tabular, parse_workbook

MAX_CELL_CHARS = 2000
MAX_TOTAL_BYTES = (
    60_000_000  # one decompressed-byte budget for a whole archive, shared by every member
)
MAX_ARCHIVE_DEPTH = 1  # an archive inside an archive is refused


@dataclass
class LoadedTables:
    format: str
    tables: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _cell(value: object) -> str:
    if isinstance(value, dict | list):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True)[
            :MAX_CELL_CHARS
        ]
    return _stringify(value)[:MAX_CELL_CHARS]


def _is_record_list(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)


def _is_keyed_section(value: object) -> bool:
    return (
        isinstance(value, dict)
        and bool(value)
        and all(isinstance(item, dict) for item in value.values())
    )


def _json_tables(value: object, loaded: LoadedTables) -> None:
    if _is_record_list(value):
        loaded.tables["records"] = [
            {k: _cell(v) for k, v in row.items()} for row in value[:MAX_ROWS]
        ]
        return
    if not isinstance(value, dict):
        loaded.notes.append("json_has_no_records")
        return
    for name, section in value.items():
        if _is_record_list(section):
            loaded.tables[name] = [
                {k: _cell(v) for k, v in row.items()} for row in section[:MAX_ROWS]
            ]
        elif _is_keyed_section(section):
            loaded.tables[name] = [
                {"_key": str(key), **{k: _cell(v) for k, v in row.items()}}
                for key, row in section.items()
            ]
        else:
            loaded.skipped.append(str(name))


async def load_tables(body: bytes, name: str = "") -> LoadedTables:
    return await _guarded_load(body, name, 0, [MAX_TOTAL_BYTES])


async def _guarded_load(body: bytes, name: str, depth: int, budget: list[int]) -> LoadedTables:
    try:
        return await _load(body, name, depth, budget)
    except Exception as exc:  # noqa: BLE001 - hostile files must never stop a daily run
        return LoadedTables("unknown", notes=[f"load_error:{type(exc).__name__}"])


async def _load(body: bytes, name: str, depth: int, budget: list[int]) -> LoadedTables:
    kind = sniff(body, None, name).kind
    loaded = LoadedTables(kind)
    if kind == "csv":
        loaded.tables["main"] = parse_tabular(body, kind).rows
    elif kind in ("xlsx", "xls"):
        for index, table in enumerate(await parse_workbook(body, kind)):
            loaded.tables[table.sheet or f"sheet{index + 1}"] = table.rows
    elif kind in ("json", "ndjson"):
        parsed = parse_json(decode_text(body, None).text)
        if parsed.value is None:
            loaded.notes.append("json_unparseable")
        else:
            if parsed.method == "repair":
                loaded.notes.append("json_repaired")
            _json_tables(parsed.value, loaded)
    elif kind in ("zip", "gzip"):
        if depth >= MAX_ARCHIVE_DEPTH:
            loaded.notes.append("nested_archive_refused")
            return loaded
        unwrapped = unwrap(body, kind, max_bytes=max(0, min(MAX_BYTES, budget[0])))
        loaded.notes += [f"archive:{n}" for n in unwrapped.notes]
        for part in unwrapped.parts:
            if len(part.body) > budget[0]:
                loaded.notes.append(f"{part.name}:archive_budget_exhausted")
                continue
            budget[0] -= len(part.body)
            inner = await _guarded_load(part.body, part.name, depth + 1, budget)
            loaded.notes += [f"{part.name}:{n}" for n in inner.notes]
            loaded.skipped += [f"{part.name}:{s}" for s in inner.skipped]
            loaded.tables |= {f"{part.name}/{t}": rows for t, rows in inner.tables.items()}
    else:
        loaded.notes.append(f"unsupported_kind:{kind}")
    return loaded


@dataclass
class CompareReport:
    rows_a: int
    rows_b: int
    only_a: list[str]
    only_b: list[str]
    columns_only_a: list[str]
    columns_only_b: list[str]
    differences: dict[str, int]
    examples: dict[str, tuple[str, str, str]]
    duplicate_keys: int

    @property
    def ok(self) -> bool:
        return not (
            self.only_a
            or self.only_b
            or self.columns_only_a
            or self.columns_only_b
            or self.differences
        )


def _same(a: str, b: str) -> bool:
    a, b = a.strip(), b.strip()
    if a == b:
        return True
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    except ValueError:
        return False


def compare_tables(a: list[dict], b: list[dict], key: str) -> CompareReport:
    """Id-keyed parity of two tables, numerically tolerant (7803000.0 equals 7803000)."""
    index_a: dict[str, dict] = {}
    index_b: dict[str, dict] = {}
    duplicates = 0
    for rows, index in ((a, index_a), (b, index_b)):
        for row in rows:
            row_key = str(row.get(key, ""))
            if row_key in index:
                duplicates += 1
            else:
                index[row_key] = row
    columns_a = {c for row in a[:50] for c in row}
    columns_b = {c for row in b[:50] for c in row}
    differences: dict[str, int] = {}
    examples: dict[str, tuple[str, str, str]] = {}
    for row_key in index_a.keys() & index_b.keys():
        for column in columns_a & columns_b:
            left, right = (
                str(index_a[row_key].get(column, "")),
                str(index_b[row_key].get(column, "")),
            )
            if not _same(left, right):
                differences[column] = differences.get(column, 0) + 1
                examples.setdefault(column, (row_key, left[:50], right[:50]))
    return CompareReport(
        len(a), len(b), sorted(index_a.keys() - index_b.keys()), sorted(index_b.keys() - index_a.keys()),
        sorted(columns_a - columns_b), sorted(columns_b - columns_a), differences, examples, duplicates,
    )  # fmt: skip
