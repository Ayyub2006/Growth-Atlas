"""Cushman and Wakefield Q3 2026 office market (net absorption and gross leasing, 8 cities) and Knight Frank H1 2026 affordability index (8 markets) -> extracts.

  extract_city_market_q3_2026.py

Cushman: the two city tables on the press page; each city list must add to the printed pan-India figure (within 0.3 msf).
Knight Frank affordability: percentages quoted in a news article about the index (secondary source, flagged as such); each quoted percentage
is looked up next to its city name in the stored text. Reads DATABASE_URL.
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
OFFICE_URL = (
    "https://www.cushmanwakefield.com/en/india/news/2026/10/india-office-market-growth-in-q3-2026"
)
AFFORD_URL = "https://www.angelone.in/news/economy/home-affordability-remains-stable-across-six-major-cities-in-h1-2026-mmr-and-ncr-stay-above-threshold-knight-frank"
CITIES = (
    "Mumbai",
    "Delhi NCR",
    "Bengaluru",
    "Chennai",
    "Pune",
    "Hyderabad",
    "Kolkata",
    "Ahmedabad",
)
AFFORDABILITY = {
    "Ahmedabad": 23,
    "Kolkata": 25,
    "Pune": 28,
    "Chennai": 29,
    "Bengaluru": 35,
    "Hyderabad": 41,
    "MMR": 69,
    "NCR": 67,
}


def page(conn: psycopg.Connection, url: str) -> tuple[str, str]:
    path = Path(
        conn.execute(
            "SELECT path FROM document WHERE url = %s ORDER BY fetched_at DESC LIMIT 1", (url,)
        ).fetchone()[0]
    )
    body = re.sub(
        r"<script.*?</script>|<style.*?</style>",
        "",
        path.read_text(errors="ignore"),
        flags=re.DOTALL,
    )
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))), hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def city_table(text: str, marker: str) -> tuple[dict[str, float], float | None]:
    """{city: msf} from the table that follows `marker` (cities in the printed order), and the PAN India figure."""
    start = text.find(marker)
    block = text[start + len(marker) : start + len(marker) + 400] if start >= 0 else ""
    values = {c: float(m[1]) for c in CITIES if (m := re.search(rf"{c} ([\d.]+)", block))}
    total = re.search(r"PAN India ([\d.]+)", block)
    return values, float(total[1]) if total else None


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        office, office_sha = page(conn, OFFICE_URL)
        afford, afford_sha = page(conn, AFFORD_URL)
    absorption, absorption_total = city_table(
        office, "Net-absorption figures across 8 cities in MSF City Q3 2026"
    )
    leasing, leasing_total = city_table(office, "GLV figures across 8 cities in MSF City Q3 2026")
    problems = []
    for label, values, total in (
        ("net absorption", absorption, absorption_total),
        ("gross leasing", leasing, leasing_total),
    ):
        if len(values) != len(CITIES):
            problems.append(f"{label}: read {len(values)} of {len(CITIES)} cities")
        elif total and abs(sum(values.values()) - total) > 0.3:
            problems.append(
                f"{label}: cities add to {sum(values.values()):.1f}, printed pan-India {total}"
            )
    rows = [
        {
            "city": c,
            "net_absorption_msf_q3_2026": absorption.get(c),
            "gross_leasing_msf_q3_2026": leasing.get(c),
        }
        for c in CITIES
    ]
    write_extract(ROOT, "cushman", "office_net_absorption_and_leasing_q3_2026", ["city", "net_absorption_msf_q3_2026", "gross_leasing_msf_q3_2026"], rows, document_sha256=office_sha, document_url=OFFICE_URL,
                  method="press-release city tables, cities added up against the printed pan-India figure", validation=problems,
                  note=f"Cushman and Wakefield India Office MarketBeat Q3 2026, million sq ft, top 8 cities. Pan-India: net absorption {absorption_total}, gross leasing about {leasing_total}.")  # fmt: skip
    quoted = [
        {
            "market": m,
            "affordability_pct_h1_2026": v,
            "verification": "verified"
            if re.search(rf"{m}\D{{0,90}}{v}%", afford)
            else "not_found_in_page",
        }
        for m, v in AFFORDABILITY.items()
    ]
    write_extract(ROOT, "knightfrank", "affordability_index_h1_2026", ["market", "affordability_pct_h1_2026", "verification"], quoted, document_sha256=afford_sha, document_url=AFFORD_URL,
                  method="percentages quoted in a news article about the Knight Frank Affordability Index, each checked next to its city name", validation=[],
                  note="SECONDARY source (news article citing Knight Frank India). Share of household income needed for home-loan EMIs; 50% is the threshold. MMR = Mumbai Metropolitan Region, NCR = National Capital Region. Confirm against the Knight Frank release before quoting as primary.")  # fmt: skip
    print(
        f"office: absorption {len(absorption)}/8 total {absorption_total}, leasing {len(leasing)}/8 total {leasing_total}; problems {problems or 'none'}"
    )
    print(
        "affordability verified:",
        sum(r["verification"] == "verified" for r in quoted),
        "of",
        len(quoted),
    )


if __name__ == "__main__":
    main()
