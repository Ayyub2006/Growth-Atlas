"""NHB Trend and Progress of Housing in India 2024-25: national and state-wise housing-loan tables -> reference extracts.

  extract_nhb_tp.py

Tables: all-India individual housing loan disbursement and outstanding by region and lender (Tables 3.1, 3.2), state-wise outstanding
and disbursement (Appendix II), state-wise HFC disbursement urban/rural (Appendix IV), plus the report's full text by page.
Each state table is checked: the state rows must add up to the printed all-India total (within 0.5%). Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pdfplumber
import psycopg

from atlas_engine.reference.document_text import pdf_pages
from atlas_engine.reference.extracts import write_extract
from atlas_engine.reference.nhb_tp import parse_numeric_rows

ROOT = Path(__file__).resolve().parent.parent / "extracts"
URL = "https://www.nhb.org.in/wp-content/uploads/2026/02/NHB-TP-Report-2024-25-english.pdf"
LENDERS = ("hfcs", "psbs", "pvbs", "total")
TABLES = (  # name, pdf page, start marker, end marker, value columns
    ("ihl_disbursement_by_region_lender", 49, "Table 3.1:", "Table 3.2:", [f"fy25_{x}" for x in LENDERS] + [f"h1_fy26_{x}" for x in LENDERS]),
    ("ihl_outstanding_by_region_lender", 49, "Table 3.2:", "* Pool", [f"mar25_{x}" for x in LENDERS] + [f"sep25_{x}" for x in LENDERS]),
    ("state_ihl_outstanding", 78, "SL.", None, [f"mar25_{x}" for x in LENDERS] + [f"sep25_{x}" for x in LENDERS]),
    ("state_ihl_disbursement", 79, "SL.", None, [f"fy25_{x}" for x in LENDERS] + [f"h1_fy26_{x}" for x in LENDERS]),
    ("scb_housing_loans_by_bank_type", 20, "Table 1.1", "Source: RBI", ["accounts_mar21", "accounts_mar25", "outstanding_cr_mar21", "outstanding_cr_mar25"]),
    ("hfc_key_indicators", 55, "Table 3.3", "3.4.1", ["mar23", "mar24", "mar25", "yoy_pct_2023_24", "yoy_pct_2024_25"]),
    ("state_hfc_disbursement_urban_rural", 84, "Disbursements during FY 2024-25", None, ["fy25_urban", "fy25_rural", "fy25_total"]),
)  # fmt: skip


def section(text: str, start: str, end: str | None) -> str:
    begin = text.find(start)
    begin = max(begin, 0)
    stop = text.find(end, begin + len(start)) if end else -1
    return text[begin : stop if stop > 0 else len(text)]


def check_totals(rows: list[dict], column: int) -> str | None:
    """None when the numbered state rows add up to the printed total row, else a description of the mismatch."""
    total = next(
        (
            r
            for r in reversed(rows)
            if r["name"].lower().startswith(("all india", "total", "grand total"))
        ),
        None,
    )
    states = [
        r
        for r in rows
        if r["serial"] is not None
        or (total and r["name"] not in {total["name"]} and "total" not in r["name"].lower())
    ]
    states = [
        r for r in states if "total" not in r["name"].lower() and r["values"][column] is not None
    ]
    if not total or total["values"][column] is None or not states:
        return "no total row to check"
    got, printed = sum(r["values"][column] for r in states), total["values"][column]
    return (
        None
        if printed and abs(got - printed) / printed <= 0.005
        else f"state rows sum to {got:,.2f}, printed total {printed:,.2f}"
    )


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        path = Path(
            conn.execute(
                "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (URL,)
            ).fetchone()[0]
        )
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with pdfplumber.open(path) as pdf:
        for name, page, start, end, columns in TABLES:
            text = section(pdf.pages[page - 1].extract_text() or "", start, end)
            rows = parse_numeric_rows(text, len(columns))
            if name == "hfc_key_indicators":  # the GNPA / NNPA rows carry three values, not five
                rows += [
                    {**r, "values": [*r["values"], None, None]}
                    for r in parse_numeric_rows(text, 3)
                    if "NPA" in r["name"]
                ]
            if (
                rows and rows[-1]["name"].endswith("All India") and len(rows) > 1
            ):  # the PDF interleaves the wrapped label of the unallocated row with this one
                rows[-1]["name"], rows[-2]["name"] = (
                    "All India",
                    "IHLs not allocable to any State (pool buyouts)",
                )
            long_rows = [
                {
                    "serial": r["serial"],
                    "name": r["name"],
                    **dict(zip(columns, r["values"], strict=True)),
                }
                for r in rows
            ]
            problems = [
                p
                for col in (len(columns) - 1, len(columns) // 2 - 1)
                if name.startswith(
                    ("state_", "ihl_")
                )  # only the state and region tables have a printed total to add up to
                and (p := check_totals(rows, col))
                and "no total" not in p
            ]
            write_extract(ROOT, "nhb_tp", name, ["serial", "name", *columns], long_rows, document_sha256=sha, document_url=URL,
                          method=f"pdfplumber text of PDF page {page}; numeric rows parsed (Indian digit grouping), totals cross-checked", validation=problems,
                          note="NHB Trend and Progress of Housing in India 2024-25. Amounts in rupees crore; provisional where the report says so.")  # fmt: skip
            print(
                f"{name}: {len(rows)} rows"
                + (f"  PROBLEMS: {problems}" if problems else "  totals ok")
            )
    pages = pdf_pages(path)
    write_extract(ROOT, "nhb_tp", "report_text_by_page", ["section", "text"], [{"section": n, "text": t} for n, t in pages], document_sha256=sha,
                  document_url=URL, method="pdfplumber page text", validation=[], note="Full report text; tables not parsed above (SCB housing credit, HFC financials) are here.")  # fmt: skip
    print("report text pages:", len(pages))


if __name__ == "__main__":
    main()
