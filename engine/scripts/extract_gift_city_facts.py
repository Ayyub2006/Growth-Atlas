"""GIFT City official headline figures (GIFT City Co. Ltd site and IFSCA home page) -> reference extract.

  extract_gift_city_facts.py

Each fact is a figure printed on an official page; the exact phrase must be found in the stored page text or the fact is marked not_found_in_page.
The GIFT City page's own figures are undated lower bounds ("More than ..."); the IFSCA figures carry an as-on date. Reads DATABASE_URL.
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
GIFT_URL, IFSCA_URL = "https://www.giftgujarat.in", "https://ifsca.gov.in"
FACTS = (  # source, metric, value, unit, as_of, phrase that must appear in the page text
    ("gift", "area_allotted_lower_bound", 29, "million sq ft", "undated", "More than 29 Million Sq Ft Allotted"),
    ("gift", "entities_operational_lower_bound", 1000, "entities", "undated", "More than 1000 Entities Operational"),
    ("gift", "employment_generated_lower_bound", 20000, "people", "undated", "Over 20 K+ Employment Generated"),
    ("gift", "banking_asset_size", 100, "usd billion", "2025-09", "Over 100 Billion USD Total Banking Asset Size (as on September 2025)"),
    ("ifsca", "registrations_authorisations_final", 1260, "count", "2026-06", "1260 IFSCA Registrations/ Authorisations (Final) (As on Jun 2026)"),
    ("ifsca", "banking_asset_size_lower_bound", 120, "usd billion", "2026-06", "USD 120 Bn+ Total Banking Asset Size (As on Jun 2026)"),
    ("ifsca", "bullion_exchange_participants", 668, "count", "2026-06", "668 No. of Intermediaries and Participants on Bullion Exchange (As on Jun 2026)"),
    ("ifsca", "techfin_ancillary_providers", 127, "count", "2026-06", "127 No. of TechFin and Ancillary Service Providers (As on Jun 2026)"),
    ("ifsca", "aviation_ship_assets_leased", 454, "count", "2026-06", "454 Total No. of Aviation and Ship Assets Leased (as on Jun 2026)"),
)  # fmt: skip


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


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        gift, gift_sha = page(conn, GIFT_URL)
        ifsca, ifsca_sha = page(conn, IFSCA_URL)
    texts = {"gift": gift, "ifsca": ifsca}
    rows = [
        {
            "source": s,
            "metric": m,
            "value": v,
            "unit": u,
            "as_of": a,
            "verification": "verified" if phrase in texts[s] else "not_found_in_page",
            "source_url": GIFT_URL if s == "gift" else IFSCA_URL,
        }
        for s, m, v, u, a, phrase in FACTS
    ]
    problems = [
        f"{r['source']}/{r['metric']}: phrase not found"
        for r in rows
        if r["verification"] != "verified"
    ]
    sha = hashlib.sha256((gift_sha + ifsca_sha).encode()).hexdigest()
    write_extract(ROOT, "gift_city", "official_headline_figures", ["source", "metric", "value", "unit", "as_of", "verification", "source_url"], rows, document_sha256=sha, document_url=f"{GIFT_URL} ; {IFSCA_URL}",
                  method="figures copied from official home pages; each phrase looked up in the stored page text", validation=problems,
                  note="GIFT City Co. Ltd and IFSCA home-page headline figures. GIFT City's own figures are undated lower bounds ('More than ...'); IFSCA's are dated. Banking asset size: USD 100 bn (Sep 2025, GIFT City) vs USD 120 bn+ (Jun 2026, IFSCA): different publishers and dates, not one series. Marketing-style headline numbers, not audited statistics.")  # fmt: skip
    print(
        f"{len(rows)} facts; verified {sum(r['verification'] == 'verified' for r in rows)}; problems {problems or 'none'}"
    )


if __name__ == "__main__":
    main()
