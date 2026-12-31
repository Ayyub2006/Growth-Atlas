"""Cushman & Wakefield: India logistics and industrial leasing H1 2026 (8-city table) and the Ahmedabad MarketBeat page facts -> reference extracts.

  extract_cushman_h1_2026.py

The city table is parsed from the press page and checked: the eight cities must add to the printed total. The Ahmedabad MarketBeat facts are
copied as sentences and each stated figure is looked up in the stored page text. Reads DATABASE_URL.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
from pathlib import Path

import psycopg

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
LOGISTICS_URL = "https://www.cushmanwakefield.com/en/india/news/2026/08/india-logistics-and-industrial-leasing-hits-in-h1-2026"
AHMEDABAD_URL = "https://www.cushmanwakefield.com/en/india/insights/ahmedabad-marketbeat"
CITIES = (
    "Ahmedabad",
    "Bengaluru",
    "Chennai",
    "Delhi NCR",
    "Hyderabad",
    "Kolkata",
    "Mumbai",
    "Pune",
)
AHMEDABAD_FACTS = (  # metric, period, value, unit, phrase that must appear in the page
    ("office_leasing", "2026-Q3", 0.23, "msf", "office leasing of ~0.23 MSF in Q3 2026"),
    ("office_net_absorption", "2026-Q3", 0.4, "msf", "Net absorption reached 0.4 MSF"),
    ("office_net_absorption_yoy", "2026-Q3", 42, "pct", "up 42% y-o-y"),
    ("office_new_supply", "2026-Q3", 0.68, "msf", "New supply of 0.68 MSF"),
    ("office_rent_growth_yoy", "2026-Q3", 4, "pct", "office rentals grew 4% annually"),
    ("office_leasing_share_gift_city", "2026-Q3", 43, "pct", "GIFT City and SBD emerged as the key Grade A office destinations, accounting for 43% and 39%"),
    ("office_leasing_share_sbd", "2026-Q3", 39, "pct", "accounting for 43% and 39% of leasing respectively"),
    ("retail_leasing", "2026-Q3", 0.13, "msf", "retail leasing of 0.13 MSF in Q3 2026"),
    ("residential_launches", "2026-Q3", 7380, "units", "7,380 residential launches in Q3 2026"),
    ("warehouse_leasing", "2026-H1", 1.8, "msf", "Warehouse leasing reached 1.8 MSF"),
)  # fmt: skip


def page(conn: psycopg.Connection, url: str) -> tuple[str, str]:
    path = Path(
        conn.execute(
            "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (url,)
        ).fetchone()[0]
    )
    raw = path.read_text(errors="ignore")
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.DOTALL)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))), hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        text, sha = page(conn, LOGISTICS_URL)
        ahd_text, ahd_sha = page(conn, AHMEDABAD_URL)
    rows, problems = [], []
    for city in CITIES:
        m = re.search(
            rf"{city} ([\d.]+) ([\d.]+) (-?\d+)%", text[text.find("Gross leasing (in MSF) YOY") :]
        )
        if not m:
            problems.append(f"{city}: row not found")
            continue
        rows.append(
            {
                "city": city,
                "h1_2026_msf": float(m[1]),
                "h1_2025_msf": float(m[2]),
                "yoy_pct": int(m[3]),
            }
        )
    total = re.search(r"Total Gross leasing ([\d.]+) ([\d.]+) (\d+)%", text)
    if total and abs(sum(r["h1_2026_msf"] for r in rows) - float(total[1])) > 0.15:
        problems.append(
            f"cities add to {sum(r['h1_2026_msf'] for r in rows):.1f}, printed total {total[1]}"
        )
    write_extract(ROOT, "cushman", "logistics_industrial_leasing_h1_2026", ["city", "h1_2026_msf", "h1_2025_msf", "yoy_pct"], rows, document_sha256=sha, document_url=LOGISTICS_URL,
                  method="press-release table, cities added up against the printed total", validation=problems,
                  note="Cushman and Wakefield India Logistics and Industrial MarketBeat H1 2026, gross leasing in million sq ft, top 8 cities.")  # fmt: skip
    facts = []
    for metric, period, value, unit, phrase in AHMEDABAD_FACTS:
        found = phrase in ahd_text
        facts.append(
            {
                "city": "Ahmedabad",
                "metric": metric,
                "period": period,
                "value": value,
                "unit": unit,
                "verification": "verified" if found else "not_found_in_page",
            }
        )
        if not found:
            problems.append(f"ahmedabad {metric}: phrase not found")
    write_extract(ROOT, "cushman", "ahmedabad_marketbeat_facts", ["city", "metric", "period", "value", "unit", "verification"], facts, document_sha256=ahd_sha, document_url=AHMEDABAD_URL,
                  method="figures copied from the page's summary sentences; each phrase checked in the stored page", validation=problems,
                  note="Cushman and Wakefield Ahmedabad MarketBeat page (Q3 2026 office, retail, residential; H1 2026 industrial). The page is a summary; the full reports are downloads.")  # fmt: skip
    print(
        f"logistics rows {len(rows)}; ahmedabad facts {len(facts)}; problems: {problems or 'none'}"
    )


if __name__ == "__main__":
    main()
