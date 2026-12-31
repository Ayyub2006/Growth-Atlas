"""NHB Trend and Progress of Housing in India: tables of Indian-grouped numbers, one row per state, region or lender group.

A row is an optional serial, a name and exactly `n` values (`-` and `--` are blanks). A name wrapped around its numbers
("Jammu and" / "11 56 ..." / "Kashmir") is rebuilt. Header, note and prose lines are never rows.
"""

from __future__ import annotations

import re

NUMBER = r"(?:\d{1,3}(?:,\d{2})*(?:,\d{3})?(?:\.\d+)?|\d+(?:\.\d+)?|--?)"
CELL = re.compile(rf"^{NUMBER}$")
SKIP_PREFIX = (
    "Table ",
    "Note",
    "(Amount",
    "Source",
    "SL.",
    "State",
    "No.",
    "Graph ",
    "Box ",
    "HFCs ",
    "Urban ",
    "Scheduled Commercial",
    "Particulars",
    "Banks ",
    "Outstanding as on",
    "Percent Variation",
    "March’",
)


def parse_number(text: str) -> float | int | None:
    text = text.strip()
    if text in ("-", "--", ""):
        return None
    cleaned = text.replace(",", "")
    return float(cleaned) if "." in cleaned else int(cleaned)


def parse_numeric_rows(text: str, n: int) -> list[dict]:
    rows: list[dict] = []
    prefix = ""  # first words of a name that wraps around its numbers
    suffix_of: dict | None = None  # the row whose name may continue on the next text line
    for line in (ln.strip() for ln in text.splitlines()):
        if not line or line.startswith(SKIP_PREFIX):
            continue
        tokens = line.split()
        cells: list[str] = []
        while tokens and CELL.match(tokens[-1]) and len(cells) < n:
            cells.insert(0, tokens.pop())
        if len(cells) == n and (tokens or prefix):
            serial = (
                int(tokens.pop(0))
                if tokens and tokens[0].isdigit() and (len(tokens) > 1 or prefix)
                else None
            )
            name = " ".join([*([prefix] if prefix else []), *tokens])
            row = {"serial": serial, "name": name, "values": [parse_number(c) for c in cells]}
            rows.append(row)
            suffix_of = row if prefix else None
            prefix = ""
        elif not re.search(r"\d", line):
            if suffix_of is not None:
                suffix_of["name"] = f"{suffix_of['name']} {line}"
                suffix_of = None
            else:
                prefix = line
    return rows
