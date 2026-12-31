"""NHB monthly housing-credit publications -> national monthly series and the state table as of 30 Sep 2024.

  extract_nhb_monthly.py

Each monthly one-pager gives individual housing loans (IHL) outstanding by lender type (HFCs, public sector banks, private sector banks,
regional rural banks) and a grand total; the four lenders must add to the total (within 0.2%). The 'Web-Upload' PDF is the state-wise
table as of 30 September 2024 (state rows must add to the printed all-India total). Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
import re
from datetime import date
from pathlib import Path

import pdfplumber
import psycopg

from atlas_engine.reference.extracts import write_extract
from atlas_engine.reference.nhb_tp import parse_numeric_rows

ROOT = Path(__file__).resolve().parent.parent / "extracts"
LENDERS = {
    "Housing Finance Companies": "hfc",
    "Public Sector Banks": "psb",
    "Private Sector Banks": "pvb",
    "Regional Rural Banks": "rrb",
}
STATE_URL_PART = "Web-Upload.pdf"


def first_page_text(path: str) -> str:
    with pdfplumber.open(path) as pdf:
        return pdf.pages[0].extract_text() or ""


def monthly_row(text: str) -> tuple[dict | None, str | None]:
    as_on = re.search(r"IHL O/s as on (\d{2})\.(\d{2})\.(\d{4})", text)
    total = re.search(r"Grand Total\s+([\d,]+)", text)
    if not as_on or not total:
        return None, None
    values = {
        key: int(m[1].replace(",", ""))
        for name, key in LENDERS.items()
        if (m := re.search(rf"{name}\s+([\d,]+)", text))
    }
    grand = int(total[1].replace(",", ""))
    problem = None
    if len(values) != 4 or abs(sum(values.values()) - grand) / grand > 0.002:
        problem = (
            f"{as_on[3]}-{as_on[2]}: lenders add to {sum(values.values()):,}, printed {grand:,}"
        )
    return {
        "as_on": date(int(as_on[3]), int(as_on[2]), int(as_on[1])).isoformat(),
        **{f"{k}_cr": v for k, v in values.items()},
        "total_cr": grand,
    }, problem


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        docs = conn.execute(
            "SELECT url, path FROM document WHERE source = 'nhb_credit' AND url LIKE '%.pdf' ORDER BY url"
        ).fetchall()
    monthly, problems, shas = [], [], []
    state_path = None
    for url, path in docs:
        if url.endswith(STATE_URL_PART):
            state_path = Path(path)
            continue
        row, problem = monthly_row(first_page_text(path))
        if row:
            monthly.append({**row, "source_url": url})
            shas.append(hashlib.sha256(Path(path).read_bytes()).hexdigest())
        if problem:
            problems.append(problem)
    monthly.sort(key=lambda r: r["as_on"])
    write_extract(ROOT, "nhb_credit", "ihl_outstanding_monthly_by_lender", ["as_on", "hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr", "source_url"], monthly, document_sha256=hashlib.sha256("".join(shas).encode()).hexdigest(),
                  document_url="https://www.nhb.org.in/government-scheme/monthly-credit-flow-data/", method="first page text of each monthly PDF; lenders added up against the printed grand total", validation=problems,
                  note="NHB monthly credit flow: individual housing loans outstanding by primary lending institution category, rupees crore, provisional. Source data submitted by PLIs on NHB's Housing Finance Repository portal.")  # fmt: skip
    print(
        f"monthly rows {len(monthly)} {monthly[0]['as_on']}..{monthly[-1]['as_on']}; problems {problems or 'none'}"
    )
    if state_path is not None:
        with pdfplumber.open(state_path) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        rows = parse_numeric_rows(text, 5)
        states = [
            {
                "serial": r["serial"],
                "state": r["name"],
                **dict(
                    zip(
                        ("hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr"),
                        r["values"],
                        strict=True,
                    )
                ),
            }
            for r in rows
        ]
        for r in states:
            r["state"] = re.sub(r"^Amount in \S+ Crore\s+", "", r["state"])
        # the PDF prints no all-India total: the states plus the 'not allotted' row must be close to the next month's national total
        everything = sum(
            r["total_cr"] or 0
            for r in states
            if r["serial"] is not None or r["state"].startswith("HLs not allotted")
        )
        october = monthly[0]["total_cr"]
        state_problems = (
            []
            if abs(everything - october) / october <= 0.02
            else [
                f"states + unallocated add to {everything:,}, October 2024 national total {october:,}"
            ]
        )
        named = [r for r in states if r["serial"] is not None]
        write_extract(ROOT, "nhb_credit", "state_ihl_outstanding_2024_09_30", ["serial", "state", "hfc_cr", "psb_cr", "pvb_cr", "rrb_cr", "total_cr"], states, document_sha256=hashlib.sha256(state_path.read_bytes()).hexdigest(),
                      document_url=next(u for u, _ in docs if u.endswith(STATE_URL_PART)), method="pdfplumber text, numeric rows parsed (Indian digit grouping)", validation=state_problems,
                      note="NHB individual home loan outstanding by state as on 30 September 2024, rupees crore. Compare with the Trend and Progress state table (March and September 2025) for state growth.")  # fmt: skip
        print(
            f"state rows {len(states)} ({len(named)} numbered); problems {state_problems or 'none'}"
        )


if __name__ == "__main__":
    main()
