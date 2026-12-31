"""Files Nash supplied by hand -> complete extracts for the Atlas full drop (no trimming, personal fields removed).

  extract_provided_files.py <state-finances.xlsx> <atlas-complete.csv> [new-platforms.json]

* RBI State Finances data workbook: EVERY row of the 'Data' sheet (all revenue and expenditure heads, all states and years), as a CSV extract. The
  property-revenue subset extracted earlier stays as it is; this is the complete sheet.
* gujarat_real_estate_atlas_complete.csv (12,312 Gujarat listings with the Atlas side's derived yield / corridor columns): every row and column except
  seller_name, which is dropped (personal data). A scan for phone numbers and e-mails in the free-text columns must find none, else the script fails.
* new_platforms_gujarat.json (28,173 Gujarat listings from other platforms with the same Atlas-side derived columns): same rule, plus the engine's hardened
  contact scan (written and decoded forms) over every text column except ids and URLs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import openpyxl

from atlas_engine.redact import contains_contact
from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
PHONE = re.compile(r"(?<![\d₹.])(?:\+?\s?91[\s-]?)?(?:\d[\s.-]?){9,}\d(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}")
FREE_TEXT = ("title", "project_name", "builder_name", "locality", "address")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state_finances(path: Path) -> None:
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True)["Data"]
    iterator = sheet.iter_rows(values_only=True)
    columns = ["appendix", "state", "budget_head", "fiscal_year", "accounts", "revised", "budget"]
    header = next(iterator)
    rows = [
        dict(zip(columns, r[:7], strict=True))
        for r in iterator
        if r and any(c is not None for c in r)
    ]
    problems = (
        []
        if len(rows) == 397_575
        and tuple(str(h) for h in header[:3]) == ("Appendix", "State/UT", "Budget Head")
        else [f"read {len(rows)} rows, expected 397,575, header {header[:3]}"]
    )
    write_extract(ROOT, "rbi", "state_finances_full_data", columns, rows, document_sha256=sha(path), document_url="https://rbidocs.rbi.org.in/rdocs/Publications/docs/ESTATES23012026AB138FB463474EBFBCC03A8FC878C45A.xlsx",
                  method="every row of the workbook's Data sheet (openpyxl read-only); no filter", validation=problems,
                  note="RBI State Finances: A Study of Budgets of 2025-26, complete data sheet: all appendices, heads, states and years; amounts in rupees crore (accounts = actuals, revised and budget estimates). The property-revenue subset is also in state_finances_property_revenue. RBI's all-states row is not the exact sum of the state rows.")  # fmt: skip
    print(f"state finances: {len(rows)} rows; problems {problems or 'none'}")


def atlas_complete(path: Path) -> None:
    csv.field_size_limit(10**8)
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        source_columns = list(reader.fieldnames or [])
        rows = list(reader)
    columns = [c for c in source_columns if c != "seller_name"]
    out = [{c: r[c] for c in columns} for r in rows]
    problems = []
    for column in FREE_TEXT:
        left = sum(
            1 for r in out if r.get(column) and (PHONE.search(r[column]) or EMAIL.search(r[column]))
        )
        if left:
            problems.append(f"{column}: {left} rows still hold a phone number or e-mail")
    if len(out) != 12312:
        problems.append(f"read {len(out)} rows, expected 12,312")
    write_extract(ROOT, "provided", "atlas_complete_gujarat_listings", columns, out, document_sha256=sha(path), document_url=f"hand-supplied file {path.name} (Atlas Data drive folder, created 25 Nov 2026 by another account)",
                  method="every row and column except seller_name; free text scanned for phone numbers and e-mails", validation=problems,
                  note="The Atlas side's 'complete' Gujarat listing sheet (Square Yards, MagicBricks, builder pages, open data) with its derived columns (benchmark_rate_locality_sqft, estimated_gross_rental_yield_pct, estimated_monthly_rent_inr, institutional_corridor/tier/rating): those derived values are the Atlas side's own and are not validated here. seller_name (353 filled) was dropped; seller_type is kept. url and title are for lineage only, not public display.")  # fmt: skip
    print(
        f"atlas complete: {len(out)} rows, {len(columns)} columns (seller_name dropped); problems {problems or 'none'}"
    )
    if problems:
        sys.exit(1)


def new_platforms(path: Path) -> None:
    rows = json.loads(path.read_text(encoding="utf-8"))
    columns = [c for c in dict.fromkeys(k for r in rows for k in r) if c != "seller_name"]
    out = [{c: ("" if r.get(c) is None else r[c]) for c in columns} for r in rows]
    problems = []
    text_columns = [
        c
        for c in columns
        if c not in ("url", "image_url", "property_id") and any(isinstance(r[c], str) for r in out)
    ]
    for column in text_columns:
        left = sum(1 for r in out if isinstance(r[column], str) and contains_contact(r[column]))
        if left:
            problems.append(f"{column}: {left} rows hold a phone number or e-mail")
    keys = {(r["source_platform"], r["property_id"]) for r in out}
    if len(out) != 28173 or len(keys) != len(out):
        problems.append(
            f"read {len(out)} rows with {len(keys)} distinct keys, expected 28,173 unique"
        )
    write_extract(ROOT, "provided", "new_platforms_gujarat_listings", columns, out, document_sha256=sha(path), document_url=f"hand-supplied file {path.name} (Atlas Data drive folder, 27 Nov 2026, another account)",
                  method="every row and column except seller_name; all text columns scanned for phone numbers and e-mails (written and decoded forms)", validation=problems,
                  note="Gujarat listings from other platforms (EasyProps, RealEstateIndia, AddressBox, PropTiger, 99acres, 1acre.in, Housing.com, open data) as supplied by the Atlas side, with their derived columns (benchmark_rate_locality_sqft, estimated_gross_rental_yield_pct, estimated_monthly_rent_inr, institutional_corridor/tier/rating, usable, flags): those derived values are not validated here. seller_name (68% filled) was dropped; seller_type is kept. url and title are for lineage only, not public display. Collected by someone else: not covered by this engine's access decisions.")  # fmt: skip
    print(
        f"new platforms: {len(out)} rows, {len(columns)} columns (seller_name dropped); problems {problems or 'none'}"
    )
    if problems:
        sys.exit(1)


def main() -> None:
    state_finances(Path(sys.argv[1]))
    atlas_complete(Path(sys.argv[2]))
    if len(sys.argv) > 3:
        new_platforms(Path(sys.argv[3]))


if __name__ == "__main__":
    main()
