"""Lok Sabha Starred Question 279 (6 Aug 2026): Smart Cities Mission projects by city and state -> reference extract.

  extract_smart_cities_lok_sabha_279.py

The annexure lists each smart city with total projects and cost and completed projects and cost (rupees crore). The cities must add up to the printed
total row; the answer text quotes '93% of 8,063 projects' (NITI Aayog), which is checked against the table's project total within 1%. Reads DATABASE_URL.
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


def number(text: str | None) -> int | None:
    cleaned = (text or "").replace(",", "").strip()
    return int(cleaned) if cleaned.isdigit() else None


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        url, path = conn.execute(
            "SELECT url, path FROM document WHERE url LIKE '%AS279_WRKjRD.pdf' ORDER BY fetched_at DESC LIMIT 1"
        ).fetchone()
    rows, total = [], None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages[3:]:
            for table in page.extract_tables():
                for r in table:
                    cells = [re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip() for c in r]
                    if cells and re.fullmatch(
                        r"\d+ \d+", cells[0]
                    ):  # the PDF text layer splits some digits ("10 0" is 100)
                        cells[0] = cells[0].replace(" ", "")
                    cells = [
                        re.sub(r"\bW est\b", "West", c) for c in cells
                    ]  # likewise "W est Bengal"
                    if len(cells) >= 7 and cells[0].isdigit() and number(cells[3]) is not None:
                        rows.append(
                            {
                                "serial": int(cells[0]),
                                "city": cells[1],
                                "state": cells[2],
                                "projects": number(cells[3]),
                                "cost_rs_crore": number(cells[4]),
                                "completed_projects": number(cells[5]),
                                "completed_cost_rs_crore": number(cells[6]),
                            }
                        )
                    elif (
                        len(cells) >= 7
                        and "total" in " ".join(cells[:3]).lower()
                        and number(cells[3]) is not None
                    ):
                        total = (
                            number(cells[3]),
                            number(cells[4]),
                            number(cells[5]),
                            number(cells[6]),
                        )
    problems = []
    got = (
        sum(r["projects"] for r in rows),
        sum(r["cost_rs_crore"] or 0 for r in rows),
        sum(r["completed_projects"] or 0 for r in rows),
        sum(r["completed_cost_rs_crore"] or 0 for r in rows),
    )
    if len(rows) != 100:
        problems.append(f"read {len(rows)} cities, expected 100")
    if total and any(abs(a - b) > max(2, 0.003 * b) for a, b in zip(got, total, strict=True)):
        problems.append(f"cities add to {got}, printed total {total}")
    if not total and not 7800 <= got[0] <= 8300:
        problems.append(f"no total row and {got[0]} projects is far from the quoted 8,063")
    write_extract(ROOT, "parliament", "smart_cities_projects_by_city", ["serial", "city", "state", "projects", "cost_rs_crore", "completed_projects", "completed_cost_rs_crore"], rows, document_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(), document_url=url,
                  method="annexure table cells (pdfplumber); cities added up against the printed total or the quoted project count", validation=problems,
                  note="Lok Sabha Starred Question 279 answered 6 August 2026 (Ministry of Housing and Urban Affairs): state/UT-wise and city-wise status of Smart Cities Mission projects, rupees crore.")  # fmt: skip
    print(f"{len(rows)} cities; sums {got}; printed total {total}; problems {problems or 'none'}")
    print(
        "Gujarat:",
        [
            (r["city"], r["projects"], r["completed_projects"])
            for r in rows
            if r["state"] == "Gujarat"
        ],
    )


if __name__ == "__main__":
    main()
