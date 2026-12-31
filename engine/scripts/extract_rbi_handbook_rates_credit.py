"""RBI Handbook of Statistics on the Indian Economy 2026: policy-rate history (Table 40), structure of interest rates (Table 59) and sectoral
deployment of bank credit (Table 42) -> reference extracts; plus the RBI 'current rates' page snapshot.

  extract_rbi_handbook_rates_credit.py

The pages hold their tables as HTML. '-' / '--' cells are not available or no change and are left empty. Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import psycopg
from selectolax.lexbor import LexborHTMLParser

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
BASE = "https://www.rbi.org.in/Scripts/PublicationsView.aspx?id="
RATES_URL = "https://www.rbi.org.in/Scripts/BS_NSDPDisplay.aspx?param=4"
DATE = re.compile(r"^\d{2}-\d{2}-\d{4}$")
YEAR = re.compile(r"^\d{4}-\d{2}( @)?$")
INTEREST_COLUMNS = [
    "call_notice_money_pct",
    "savings_deposit_pct",
    "term_deposit_1_3y_pct",
    "term_deposit_3_5y_pct",
    "term_deposit_above_5y_pct",
    "lending_rate_pct",
    "mclr_1yr_pct",
    "walr_outstanding_pct",
    "walr_fresh_pct",
    "mclr_1yr_median_pct",
    "wadtdr_outstanding_pct",
]
POLICY_COLUMNS = ["bank_rate", "repo", "reverse_repo", "sdf", "msf", "crr", "slr"]
SNAPSHOT_ITEMS = (
    "Policy Repo Rate",
    "Standing Deposit Facility (SDF) Rate",
    "Marginal Standing Facility (MSF) Rate",
    "Bank Rate",
    "Base Rate",
    "MCLR (Overnight)",
    "Cash Reserve Ratio",
    "Statutory Liquidity Ratio",
)


def load(conn: psycopg.Connection, url: str) -> tuple[Path, list[list[str]]]:
    path = Path(
        conn.execute(
            "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (url,)
        ).fetchone()[0]
    )
    tree = LexborHTMLParser(path.read_text(errors="ignore"))
    rows = [
        [re.sub(r"\s+", " ", c.text()).strip() for c in tr.css("td,th")]
        for table in tree.css("table")
        for tr in table.css("tr")
        if len(table.css("tr")) < 200
    ]
    return path, [
        r for r in rows if r and len(" ".join(r)) < 400
    ]  # drops the page's notes blob and flattened copies


def unique(rows: list[dict], *keys: str) -> list[dict]:
    """First row per key: the page repeats each table as a flattened copy."""
    seen: dict[tuple, dict] = {}
    for row in rows:
        seen.setdefault(tuple(row[k] for k in keys), row)
    return list(seen.values())


def clean(value: str) -> str:
    return "" if value in ("-", "--", "..") else value


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        p40, r40 = load(conn, BASE + "23865")
        p59, r59 = load(conn, BASE + "23884")
        p42, r42 = load(conn, BASE + "23867")
        pnow = Path(
            conn.execute(
                "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1",
                (RATES_URL,),
            ).fetchone()[0]
        )
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    policy = [
        {
            "effective_date": f"{r[0][6:]}-{r[0][3:5]}-{r[0][:2]}",
            **dict(zip(POLICY_COLUMNS, map(clean, r[1:8]), strict=True)),
        }
        for r in r40
        if DATE.match(r[0]) and len(r) == 8
    ]
    policy = unique(policy, "effective_date")
    write_extract(ROOT, "rbi", "policy_rates_history", ["effective_date", *POLICY_COLUMNS], policy, document_sha256=sha(p40), document_url=BASE + "23865",
                  method="HTML table of the RBI Handbook 2026 Table 40; one row per effective date, empty = no change", validation=[] if len(policy) > 100 else [f"only {len(policy)} rows"],
                  note="Major monetary policy rates and reserve requirements: bank rate, repo, reverse repo, SDF, MSF (per cent), CRR and SLR (per cent). History ends at the Handbook cut-off (31 July 2026); later changes are on the RBI current-rates page.")  # fmt: skip
    interest = [
        {
            "year_end_march": r[0].replace(" @", ""),
            "as_on_note": "as on July 3, 2026 (WALR/MCLR median May 2026)" if "@" in r[0] else "",
            **dict(zip(INTEREST_COLUMNS, map(clean, r[1:12]), strict=True)),
        }
        for r in r59
        if YEAR.match(r[0]) and len(r) == 12
    ]
    interest = unique(interest, "year_end_march")
    write_extract(ROOT, "rbi", "structure_of_interest_rates", ["year_end_march", "as_on_note", *INTEREST_COLUMNS], interest, document_sha256=sha(p59), document_url=BASE + "23884",
                  method="HTML table of the RBI Handbook 2026 Table 59", validation=[] if len(interest) >= 15 else [f"only {len(interest)} rows"],
                  note="Per cent per annum at end-March: call money, five major banks' deposit rates (savings, term) and lending rate (BPLR, base rate or MCLR overnight by period), 1-year MCLR, weighted-average lending and deposit rates. Ranges are low-high.")  # fmt: skip
    credit = []
    years = next((r for r in r42 if len(r) == 5 and all(YEAR.match(c) for c in r)), None)
    for r in r42:
        if years and len(r) == 6 and r[1].isdigit():
            credit += [
                {
                    "sector": re.sub(r"(?<=[a-z)])\d$", "", r[0]),
                    "fiscal_year": y,
                    "outstanding_rs_crore": int(v),
                }
                for y, v in zip(years, r[1:], strict=True)
            ]
    credit = unique(credit, "sector", "fiscal_year")
    wanted = {"4.2 Housing (Including Priority Sector Housing)", "3.8 Commercial Real Estate"}
    problems = (
        []
        if wanted <= {c["sector"] for c in credit} and years
        else ["housing or commercial real estate row missing"]
    )
    write_extract(ROOT, "rbi", "sectoral_bank_credit_outstanding", ["sector", "fiscal_year", "outstanding_rs_crore"], credit, document_sha256=sha(p42), document_url=BASE + "23867",
                  method="HTML table of the RBI Handbook 2026 Table 42; sector rows with five fiscal-year values", validation=problems,
                  note="Sectoral deployment of non-food gross bank credit, outstanding at the last reporting Friday of March, rupees crore, provisional. Includes personal housing loans (4.2), priority-sector housing (5.4), commercial real estate (3.8), HFC borrowing (3.9.1), construction-related industry rows.")  # fmt: skip
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", pnow.read_text(errors="ignore")))
    snapshot = []
    for item in SNAPSHOT_ITEMS:
        m = re.search(rf"{re.escape(item)} ((?:[\d./]+ ?){{6}})", text)
        if m:
            snapshot.append({"item": item, "values_in_page_column_order": m[1].strip()})
    write_extract(ROOT, "rbi", "current_rates_snapshot_2026_11", ["item", "values_in_page_column_order"], snapshot, document_sha256=sha(pnow), document_url=RATES_URL,
                  method="text of the RBI current-rates page, six weekly columns", validation=[] if len(snapshot) >= 6 else [f"only {len(snapshot)} items"],
                  note="Weekly columns of the page dated 20 Nov 2026: 14 Nov 2025, 16 Oct, 23 Oct, 30 Oct, 6 Nov, 13 Nov 2026. Base Rate and MCLR show a low/high pair.")  # fmt: skip
    print(
        f"policy {len(policy)} rows {policy[0]['effective_date']}..{policy[-1]['effective_date']}; interest {len(interest)}; credit {len(credit)} cells; snapshot {len(snapshot)}; problems {problems or 'none'}"
    )
    print(
        "housing credit:",
        [
            (c["fiscal_year"], c["outstanding_rs_crore"])
            for c in credit
            if c["sector"].startswith("4.2")
        ],
    )


if __name__ == "__main__":
    main()
