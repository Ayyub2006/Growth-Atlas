"""RBI House Price Index (DBIE text export): one block per base year, a city header line, then one row per quarter."""

from __future__ import annotations

import re

MULTI_WORD_CITIES = ("Gautam Buddha Nagar", "All India")
BASE_YEAR = re.compile(r"^Base Year\s*:\s*(\d{4}-\d{2})\s*=\s*100")
QUARTER = re.compile(r"^(Q[1-4]\.(\d{4}-\d{2}))(\(P\))?(?:\\?\*\\?\*)?\s+(.*)$")
NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
COLUMNS = ("base_year", "quarter", "fiscal_year", "city", "index", "provisional")


def _cities(header: str) -> list[str]:
    for name in MULTI_WORD_CITIES:
        header = header.replace(name, name.replace(" ", "_"))
    return [c.replace("_", " ") for c in header.split()]


def parse_hpi_export(text: str) -> list[dict]:
    rows, base, cities = [], "", []
    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        if match := BASE_YEAR.match(line):
            base, cities = match.group(1), []
            continue
        if base and not cities and not line.startswith(("Q", "Note")):
            cities = _cities(line)
            continue
        if not (match := QUARTER.match(line)) or not cities:
            continue
        quarter, fiscal_year, provisional, rest = match.groups()
        values = rest.split()
        if (
            not all(NUMBER.match(v) for v in values)
            or len(values) > len(cities)
            or len(values) < len(cities) - 1
        ):
            raise ValueError(f"{base} {quarter}: {len(values)} values for {len(cities)} columns")
        for city, value in zip(cities, values, strict=False):
            rows.append({"base_year": base, "quarter": quarter, "fiscal_year": fiscal_year, "city": city, "index": float(value), "provisional": bool(provisional)})  # fmt: skip
    return rows
