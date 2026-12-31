"""RBI sectoral deployment of bank credit (SIBC) workbook -> reference extract.

  extract_rbi_sibc.py <path-to-SIBCS...xlsx> <source-url>

Statement 1 (major sectors, incl. housing and commercial real estate) and Statement 2 (industries, incl. construction, cement, steel,
infrastructure): rupees crore outstanding at three reference dates and the percentage change between them. Reference dates differ between
blocks of a statement, so each row carries its own dates. The housing row is cross-checked against the RBI Handbook Table 42 extract
(same March 2026 date, within 0.5%). The workbook was saved by hand from RBI's site (its host blocks scripts); the file's SHA-256 is recorded.
"""

from __future__ import annotations

import csv
import glob
import hashlib
import re
import sys
from pathlib import Path

import openpyxl

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
DATE = re.compile(r"^\d{1,2}\.[A-Za-z]{3},\d{4}$")


def number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse(workbook) -> list[dict]:
    out = []
    for sheet in workbook:
        dates: list[str] = []
        for row in sheet.iter_rows(values_only=True):
            label = row[0]
            cells = [c for c in row[1:6]]
            if (
                label is None
                and sum(isinstance(c, str) and bool(DATE.match(c)) for c in cells) >= 3
            ):
                dates = [str(c) for c in cells[:3]]
            elif (
                label
                and dates
                and all(number(c) is not None for c in cells[:5])
                and not str(label).startswith("(")
            ):
                values = [number(c) for c in cells[:5]]
                out.append({"statement": sheet.title, "sector": re.sub(r"\s+", " ", str(label)).strip(), "date_1": dates[0], "date_2": dates[1], "date_3": dates[2],
                            "outstanding_1_rs_crore": round(values[0], 2), "outstanding_2_rs_crore": round(values[1], 2), "outstanding_3_rs_crore": round(values[2], 2),
                            "change_1_to_2_pct": round(values[3], 2), "change_2_to_3_pct": round(values[4], 2)})  # fmt: skip
    return out


def main() -> None:
    path, url = Path(sys.argv[1]), sys.argv[2]
    rows = parse(openpyxl.load_workbook(path, data_only=True))
    problems = []
    housing = next((r for r in rows if r["sector"].startswith("4.2")), None)
    handbook = glob.glob(str(ROOT / "rbi" / "sectoral_bank_credit_outstanding_*.csv"))
    if housing is None or len(rows) < 60:
        problems.append(f"read {len(rows)} rows; housing row {'found' if housing else 'missing'}")
    elif handbook:
        with Path(handbook[0]).open(newline="") as fh:
            ref = next(
                (
                    float(r["outstanding_rs_crore"])
                    for r in csv.DictReader(fh)
                    if r["sector"].startswith("4.2") and r["fiscal_year"] == "2025-26"
                ),
                None,
            )
        if ref and abs(housing["outstanding_3_rs_crore"] - ref) / ref > 0.005:
            problems.append(
                f"housing {housing['outstanding_3_rs_crore']:,.0f} differs from the Handbook Table 42 figure {ref:,.0f}"
            )
    columns = [
        "statement",
        "sector",
        "date_1",
        "date_2",
        "date_3",
        "outstanding_1_rs_crore",
        "outstanding_2_rs_crore",
        "outstanding_3_rs_crore",
        "change_1_to_2_pct",
        "change_2_to_3_pct",
    ]
    write_extract(ROOT, "rbi", "sibc_sectoral_credit_mar_2026", columns, rows, document_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), document_url=url,
                  method="workbook sheets Statement 1 and 2 read with openpyxl; rows with a label and five numbers under the nearest date header", validation=problems,
                  note="RBI Sectoral Deployment of Bank Credit, statement for the reporting date 31 March 2026 (file SIBCS30042026), rupees crore, provisional. Covers select banks (about 95% of non-food credit). Dates differ between blocks: see date_1..3 on each row.")  # fmt: skip
    print(f"{len(rows)} rows; problems {problems or 'none'}")
    print(
        "housing:",
        housing and (housing["outstanding_3_rs_crore"], housing["change_2_to_3_pct"]),
        "| construction:",
        next(
            (
                (r["outstanding_3_rs_crore"], r["change_2_to_3_pct"])
                for r in rows
                if "Construction" in r["sector"]
            ),
            None,
        ),
    )


if __name__ == "__main__":
    main()
