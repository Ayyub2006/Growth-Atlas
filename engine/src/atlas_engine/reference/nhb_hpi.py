"""NHB RESIDEX annual-report Annexure III: city-wise HPI at assessment prices, 50 cities, five quarterly index values and changes."""

from __future__ import annotations

import re

COLUMNS = ("serial", "city", "index_mar24", "index_jun24", "index_sep24", "index_dec24", "index_mar25",
           "qoq_pct_jun24", "qoq_pct_sep24", "qoq_pct_dec24", "qoq_pct_mar25", "yoy_pct_mar25")  # fmt: skip
NUMBER = r"-?\d+\.\d"  # published changes always carry one decimal, which keeps the next row's serial out of a row
ROW = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s+([A-Za-z][A-Za-z .&'()/-]*?)\s+((?:\d{{2,3}}\s+){{5}})((?:{NUMBER}\s+){{4}}{NUMBER})(?=\s|$)"
)
TOLERANCE = 0.7  # percentage points: the published YoY is rounded from unrounded indices


def parse_annexure_iii(text: str) -> list[dict]:
    """Rows of the table from the page text. Wrapped rows (city on one line, numbers on the next) are joined first."""
    joined = re.sub(r"\s*\n\s*", " ", text)
    rows = []
    for match in ROW.finditer(joined):
        serial, city, indices, changes = match.groups()
        index_values = [int(v) for v in indices.split()]
        change_values = [float(v) for v in changes.split()]
        rows.append(
            dict(
                zip(
                    COLUMNS, [int(serial), city.strip(), *index_values, *change_values], strict=True
                )
            )
        )
    return rows


def validate_rows(rows: list[dict]) -> list[str]:
    """Rows whose published YoY change disagrees with their own Mar-24 and Mar-25 indices (a mis-read digit or a wrong row)."""
    problems = []
    for row in rows:
        implied = (row["index_mar25"] / row["index_mar24"] - 1) * 100
        if abs(implied - row["yoy_pct_mar25"]) > TOLERANCE:
            problems.append(
                f"{row['city']}: YoY {row['yoy_pct_mar25']} but indices imply {implied:.1f}"
            )
    return problems
