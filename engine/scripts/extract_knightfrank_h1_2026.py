"""Knight Frank India Real Estate Office and Residential Market, H1 2026: per-city market-summary tables -> reference extracts.

  extract_knightfrank_h1_2026.py

Residential summary per city (launches, sales, average price, unsold inventory, quarters to sell, age) and office summary per city
(completions, transactions, rent, stock, vacancy). A city's field that cannot be read from the page is left empty and reported, never guessed.
Reads DATABASE_URL.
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
URL = "https://content.knightfrank.com/research/3116/documents/en/india-real-estate-office-and-residential-market-h1-2026-12927.pdf"
NUM = r"-?\(?[\d,]+(?:\.\d+)?\)?"
PCT = r"-?\d+(?:\.\d+)?"


def num(text: str | None) -> float | None:
    return float(text.replace(",", "").strip("()")) if text else None


def first(pattern: str, text: str, group: int = 1) -> str | None:
    match = re.search(pattern, text, re.DOTALL)
    return match.group(group) if match else None


def residential(text: str) -> dict:
    out = {}
    for key, label in (("launches", "Launches"), ("sales", "Sales")):
        m = re.search(rf"{label}\n({NUM}) ({PCT})% ({NUM}) ({PCT})%", text)
        (
            out[f"{key}_h1_2026"],
            out[f"{key}_yoy_pct_h1_2026"],
            out[f"{key}_2025"],
            out[f"{key}_yoy_pct_2025"],
        ) = (num(m[1]), num(m[2]), num(m[3]), num(m[4])) if m else (None,) * 4
    m = re.search(
        rf"Average price in\n?\s*INR ({NUM}) \(INR ({NUM})\) ({PCT})% INR ({NUM}) \(INR ({NUM})\) ({PCT})%",
        text,
    )
    if m:
        out.update(
            price_inr_sqm_h1_2026=num(m[1]),
            price_inr_sqft_h1_2026=num(m[2]),
            price_yoy_pct_h1_2026=num(m[3]),
            price_inr_sqm_2025=num(m[4]),
            price_inr_sqft_2025=num(m[5]),
            price_yoy_pct_2025=num(m[6]),
        )
    else:  # two-column layout: the figures of both years come on one line, the changes on the next
        m = re.search(
            rf"Average price in INR ({NUM}) INR ({NUM})\n({PCT})% ({PCT})%\nINR/sq m \(INR/sq ft\) \(INR ({NUM})\) \(INR ({NUM})\)",
            text,
        )
        if m:
            out.update(
                price_inr_sqm_h1_2026=num(m[1]),
                price_inr_sqm_2025=num(m[2]),
                price_yoy_pct_h1_2026=num(m[3]),
                price_yoy_pct_2025=num(m[4]),
                price_inr_sqft_h1_2026=num(m[5]),
                price_inr_sqft_2025=num(m[6]),
            )
    block = re.search(
        rf"Source: Knight Frank Research\n({NUM})\n({NUM})\nUnsold inventory.*?\n({PCT})%\n({NUM})\nChange \(YoY\)",
        text,
        re.DOTALL,
    )
    if block:
        out.update(
            unsold_units_h1_2026=num(block[1]),
            quarters_to_sell=num(block[2]),
            unsold_change_yoy_pct=num(block[3]),
            unsold_age_quarters=num(block[4]),
        )
    return out


def office(text: str) -> dict:
    out = {}
    for key, label in (("completions", "Completions"), ("transactions", "Transactions")):
        # strictly the next line: a "-" cell must not borrow the next row's numbers
        lead = (
            r"Completions in mn sq m\n"
            if key == "completions"
            else r"Transactions in mn sq m\n\(mn sq ft\) "
        )
        m = re.search(rf"{lead}({NUM}) \(({NUM})\) ({PCT})% ({NUM}) \(({NUM})\) ({PCT})%", text)
        if m:
            out.update(
                {
                    f"{key}_mn_sqft_h1_2026": num(m[2]),
                    f"{key}_yoy_pct_h1_2026": num(m[3]),
                    f"{key}_mn_sqft_2025": num(m[5]),
                    f"{key}_yoy_pct_2025": num(m[6]),
                }
            )
    m = re.search(
        rf"Average transacted rent in INR/sq m/month\n\(INR/sq ft/month\) ({NUM}) \(({NUM})\) ({PCT})%",
        text,
    )
    if m:
        out.update(rent_inr_sqft_month_h1_2026=num(m[2]), rent_yoy_pct_h1_2026=num(m[3]))
    m = re.search(rf"Source: Knight Frank Research\n({NUM}) \(({NUM})\)\n({NUM})%\nStock", text)
    if m:
        out.update(stock_mn_sqft=num(m[2]), vacancy_pct_h1_2026=num(m[3]))
    return out


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        path = Path(
            conn.execute(
                "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (URL,)
            ).fetchone()[0]
        )
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    res_rows, off_rows, missing = [], [], []
    with pdfplumber.open(path) as pdf:
        pages = [(i + 1, p.extract_text() or "") for i, p in enumerate(pdf.pages)]
    for number, text in pages:
        head = text.splitlines()[0] if text else ""
        city = re.split(r"\s*- Residential Market", head)[0].strip()
        if head.endswith("- Residential Market") and "Parameter H1 2026" in text:
            row = residential(text)
            res_rows.append({"city": city, "pdf_page": number, **row})
            if len(row) < 11:
                missing.append(f"residential {city} p{number}: {len(row)} fields read")
        if "Stock mn sq m" in text and "- Office Market" in text:
            city_office = re.search(r"([A-Za-z]+)\s*[-–]\s*Office Market", text)
            row = office(text)
            off_rows.append(
                {"city": city_office[1] if city_office else "?", "pdf_page": number, **row}
            )
            if len(row) < 8:
                missing.append(f"office p{number}: {len(row)} fields read")
    for name, rows in (
        ("residential_market_summary_h1_2026", res_rows),
        ("office_market_summary_h1_2026", off_rows),
    ):
        columns = sorted(
            {k for r in rows for k in r},
            key=lambda k: ("city", "pdf_page").index(k) if k in ("city", "pdf_page") else 9,
        )
        write_extract(ROOT, "knightfrank", name, columns, rows, document_sha256=sha, document_url=URL, method="pdfplumber text of the city market-summary pages, regex per layout", validation=missing,
                      note="Knight Frank Research, India Real Estate Office and Residential Market, Jan-Jun 2026. Empty cells were not readable from the page. Check the PDF page before quoting.")  # fmt: skip
        print(name, len(rows), "rows;", [r["city"] for r in rows])
    print("unread:", missing or "none")


if __name__ == "__main__":
    main()
