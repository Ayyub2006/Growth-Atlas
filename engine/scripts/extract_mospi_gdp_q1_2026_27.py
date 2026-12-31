"""MoSPI press note on GDP estimates for Q1 2026-27: quarterly GVA by sector (constant and current prices) -> reference extract.

  extract_mospi_gdp_q1_2026_27.py

Statement 1 (constant prices) and Statement 3 (current prices): quarterly levels for Q1 of 2024-25, 2025-26 and 2026-27 (rupees crore) and the
percentage change over the previous year. The primary, secondary and tertiary sectors must add to GVA at basic prices (within 0.2%). Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import pdfplumber
import psycopg

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
URL_PART = "Press%20Note%20on%20GDP%20Estimates%20for%20Q1%202026-27.pdf"
COLUMNS = ["q1_2024_25", "q1_2025_26", "q1_2026_27", "yoy_pct_2025_26", "yoy_pct_2026_27"]


NUMBERS = r"(-?[\d,]+) (-?[\d,]+) (-?[\d,]+) (-?[\d.]+)(?: (-?[\d.]+))?"
ROW = re.compile(rf"^(?P<name>\S.*?) ?{NUMBERS}$")


def parse_rows(block: str) -> list[dict]:
    """Sector rows with three quarterly levels and two percentage changes; a label wrapped over lines is joined (the numbers sit on the middle line)."""
    lines = [ln.strip() for ln in block.splitlines()]
    rows, pending = [], ""
    for index, line in enumerate(lines):
        m = (
            ROW.match(line)
            if not re.match(r"^\(?[\d.,-]+", line) or re.match(r"^\d\.\d? ?\S", line)
            else None
        )
        only = re.fullmatch(NUMBERS, line)
        if only:
            name = pending + (
                " " + lines[index + 1]
                if index + 1 < len(lines) and re.fullmatch(r"[A-Za-z &]+", lines[index + 1])
                else ""
            )
            groups = only.groups()
        elif m and not line.startswith(("Percentage", "Quarterly", "Statement")):
            name, groups = m["name"], m.groups()[1:]
        else:
            pending = line if re.match(r"^\d\.\d", line) else pending
            continue
        values = [float(g.replace(",", "")) for g in groups if g is not None]
        if len(values) == 5:
            rows.append({"name": name.strip(), "values": values})
    return rows


def section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin : text.index(end, begin)]


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        url, path = conn.execute(
            "SELECT url, path FROM document WHERE url LIKE %s ORDER BY fetched_at DESC LIMIT 1",
            (f"%{URL_PART}",),
        ).fetchone()
    with pdfplumber.open(path) as pdf:
        text = "\n".join((pdf.pages[n].extract_text() or "") for n in (8, 9))
    out, problems = [], []
    for prices, start, end in (
        ("constant", "Statement 1:", "Statement 2:"),
        ("current", "Statement 3:", "Statement 4:"),
    ):
        rows = parse_rows(section(text, start, end))
        by = {r["name"]: r["values"] for r in rows}
        sectors = [
            v for k, v in by.items() if k.startswith(("1. Primary", "2. Secondary", "3. Tertiary"))
        ]
        gva = next((v for k, v in by.items() if k.startswith("GVA at Basic")), None)
        if (
            len(sectors) != 3
            or gva is None
            or abs(sum(s[2] for s in sectors) - gva[2]) / gva[2] > 0.002
        ):
            problems.append(f"{prices} prices: sectors do not add to GVA at basic prices")
        out += [
            {"prices": prices, "sector": r["name"], **dict(zip(COLUMNS, r["values"], strict=True))}
            for r in rows
        ]
    write_extract(ROOT, "mospi", "gdp_gva_by_sector_q1_2026_27", ["prices", "sector", *COLUMNS], out, document_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(), document_url=url,
                  method="pdfplumber text of Statements 1 and 3; sectors added up against GVA at basic prices", validation=problems,
                  note="MoSPI press note, quarterly GVA at basic prices by sector, rupees crore; a single quarter (Q1 2026-27, April-June 2026) and its two prior-year Q1s. Includes Construction and 'Financial, Real Estate, Ownership of dwelling, IT & Professional Services'.")  # fmt: skip
    print(f"{len(out)} rows; problems {problems or 'none'}")
    print(
        [
            (r["prices"], r["sector"][:34], r["yoy_pct_2026_27"])
            for r in out
            if "Construction" in r["sector"] or "Real Estate" in r["sector"]
        ]
    )


if __name__ == "__main__":
    main()
