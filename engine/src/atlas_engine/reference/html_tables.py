"""Generic HTML tables -> long-form rows (table, title, row, column, value). Titles come from the nearest preceding heading."""

from __future__ import annotations

import re
from dataclasses import dataclass

from selectolax.lexbor import LexborHTMLParser

MAX_TABLES = 200
MAX_ROWS = 5000


@dataclass(frozen=True)
class Table:
    index: int
    title: str
    headers: list[str]
    rows: list[list[str]]


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.text(strip=True)).strip()


def extract_tables(html: str) -> list[Table]:
    tree = LexborHTMLParser(html)
    title, tables = "", []
    for node in tree.css("h1, h2, h3, h4, table"):
        if node.tag != "table":
            title = _text(node)
            continue
        rows = [[_text(cell) for cell in tr.css("th, td")] for tr in node.css("tr")[:MAX_ROWS]]
        rows = [r for r in rows if any(r)]
        if not rows:
            continue
        has_header = bool(node.css("tr")[0].css("th")) or not any(
            re.search(r"\d", c) for c in rows[0]
        )
        headers, body = (
            (rows[0], rows[1:])
            if has_header
            else ([f"col{i + 1}" for i in range(len(rows[0]))], rows)
        )
        tables.append(Table(len(tables), title, headers, body))
        if len(tables) >= MAX_TABLES:
            break
    return tables


def to_long_rows(tables: list[Table]) -> list[dict]:
    out = []
    for table in tables:
        for number, row in enumerate(table.rows, start=1):
            for column, value in zip(table.headers, row, strict=False):
                out.append(
                    {
                        "table_index": table.index,
                        "table_title": table.title,
                        "row_number": number,
                        "column": column,
                        "value": value,
                    }
                )
    return out
