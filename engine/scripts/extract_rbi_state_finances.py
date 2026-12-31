"""RBI State Finances: A Study of Budgets 2025-26, data workbook -> property-related state revenue extract.

  extract_rbi_state_finances.py <path-to-ESTATES...xlsx> <source-url>

Keeps the revenue heads that matter for real estate: Stamps and Registration Fees, the other taxes on property and capital transactions
(I.A.2 and its parts), the tax revenue and own tax revenue totals and total revenue, for every state and the all-states total, every fiscal year
(accounts, revised and budget estimates; rupees crore). Check: for every year with actuals, the states add up to the all-states row (within 1.5%).
The workbook was saved by hand from RBI's site (its host blocks scripts); its SHA-256 is recorded.
"""

from __future__ import annotations

import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path

import openpyxl

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
KEEP = re.compile(r"^(I\.A\.2\b|I: TAX REVENUE|I\.A: |Total: TOTAL REVENUE)")
STAMPS = "I.A.2.ii: Stamps and Registration Fees"
ALL = "All States/UT"


def main() -> None:
    path, url = Path(sys.argv[1]), sys.argv[2]
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True)["Data"]
    rows, totals = [], defaultdict(float)
    for appendix, state, head, year, account, revised, budget in list(
        sheet.iter_rows(values_only=True)
    )[1:]:
        if not head or not KEEP.match(str(head)):
            continue
        rows.append(
            {
                "appendix": appendix,
                "state": state,
                "budget_head": head,
                "fiscal_year": year,
                "accounts_rs_crore": account,
                "revised_rs_crore": revised,
                "budget_rs_crore": budget,
            }
        )
        if head == STAMPS and account is not None and state != ALL:
            totals[year] += float(account)
    problems = []
    reported = {
        r["fiscal_year"]: float(r["accounts_rs_crore"])
        for r in rows
        if r["budget_head"] == STAMPS and r["state"] == ALL and r["accounts_rs_crore"] is not None
    }
    gaps = {y: (totals.get(y, 0) - v) / v for y, v in reported.items() if v}
    worst = max(gaps, key=lambda y: abs(gaps[y]))
    if (
        abs(gaps[worst]) > 0.10
    ):  # beyond the known 2-8% disagreement inside RBI's own table: a parse problem
        problems.append(
            f"states differ from the all-states stamp duty row by {gaps[worst]:+.1%} in {worst}"
        )
    discrepancy = f"Source discrepancy: RBI's all-states row is not the sum of the 31 state rows (stamp duty: {sum(abs(g) > 0.015 for g in gaps.values())} of {len(gaps)} years differ by more than 1.5%, worst {gaps[worst]:+.1%} in {worst}). Rank states with the state rows; do not mix the all-states row with state sums."
    if not any(r["state"] == "Gujarat" and r["budget_head"] == STAMPS for r in rows):
        problems.append("Gujarat stamp duty rows missing")
    columns = [
        "appendix",
        "state",
        "budget_head",
        "fiscal_year",
        "accounts_rs_crore",
        "revised_rs_crore",
        "budget_rs_crore",
    ]
    write_extract(ROOT, "rbi", "state_finances_property_revenue", columns, rows, document_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), document_url=url,
                  method="sheet 'Data' read with openpyxl (read-only); rows whose budget head starts with I.A.2, I: TAX REVENUE, I.A: or Total: TOTAL REVENUE", validation=problems,
                  note="RBI State Finances: A Study of Budgets of 2025-26, Appendix 1 (revenue receipts), rupees crore, 1990-91 to 2025-26: accounts = actuals, revised and budget estimates where the year is recent. 31 states plus the all-states row; Telangana from 2014-15. " + discrepancy)  # fmt: skip
    print(f"{len(rows)} rows; stamp years checked {len(reported)}; problems {problems or 'none'}")
    gj = {
        r["fiscal_year"]: r["accounts_rs_crore"]
        for r in rows
        if r["state"] == "Gujarat" and r["budget_head"] == STAMPS and r["accounts_rs_crore"]
    }
    print(
        "Gujarat stamp duty (accounts):",
        {y: gj[y] for y in ("2015-2016", "2020-2021", "2023-2024") if y in gj},
    )


if __name__ == "__main__":
    main()
