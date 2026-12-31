"""Turn the stored MagicBricks rates pages into reference tables under engine/extracts/magicbricks_rates/.

  extract_mb_rates.py     writes: city locality cards, the quarter series per locality, current rates per property type

Reads DATABASE_URL. The document hash in each .meta.json is a hash over the sorted hashes of every page used.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import psycopg

from atlas_engine.reference.extracts import write_extract
from atlas_engine.reference.mb_rates import parse_city_page, parse_locality_page

ROOT = Path(__file__).resolve().parent.parent / "extracts"
LOCALITY_URL = re.compile(
    r"/Property-Rates-Trends/(?P<kind>[A-Za-z-]+?)-rates-(?P<locality>.+)-in-(?P<city>[A-Za-z]+)$"
)


def _meta_hash(hashes: list[str]) -> str:
    return hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest()


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        docs = conn.execute(
            "SELECT url, path, sha256 FROM document WHERE source = 'magicbricks_rates' AND status = 200"
        ).fetchall()
    cards, series, types, city_hashes, loc_hashes, problems = [], [], [], [], [], []
    for url, path, sha in docs:
        html = Path(path).read_text(errors="ignore")
        if "/ALL-RESIDENTIAL-rates-in-" in url:
            try:
                cards += parse_city_page(html)
                city_hashes.append(sha)
            except ValueError as exc:
                problems.append(f"{url}: {exc}")
        elif match := LOCALITY_URL.search(url):
            city, locality = match["city"], match["locality"].replace("-", " ")
            try:
                page = parse_locality_page(html)
            except Exception as exc:  # noqa: BLE001 - one bad page must not abort the extract
                problems.append(f"{url}: {type(exc).__name__}")
                continue
            if not page["series"] and not page["types"]:
                problems.append(f"{url}: no embedded data")
                continue
            loc_hashes.append(sha)
            series += [
                {
                    "city": city,
                    "locality": locality,
                    "page_type": match["kind"].replace("-", " "),
                    **row,
                }
                for row in page["series"]
            ]
            types += [{"city": city, "locality": locality, **row} for row in page["types"]]
    note = "MagicBricks Property Rates & Trends: rupees per sq ft, asking-price based. Quarter labels as printed (Jul-Sep'26 = Q2 FY27)."
    url = "https://www.magicbricks.com/Property-Rates-Trends"
    write_extract(ROOT, "magicbricks_rates", "city_locality_rate_cards", ["city", "locality", "low", "high", "avg", "qoq_pct", "period", "trend_url"], cards,
                  document_sha256=_meta_hash(city_hashes), document_url=url, method="city rate pages: locality cards with View trends links", validation=problems[:50], note=note)  # fmt: skip
    write_extract(ROOT, "magicbricks_rates", "locality_quarter_series", ["city", "locality", "page_type", "quarter", "avg", "low", "high"], series,
                  document_sha256=_meta_hash(loc_hashes), document_url=url, method="embedded quarterValues/averageRangeValues/lowerRangeValues/upperRangeValues JSON on each locality page", validation=problems[:50], note=note)  # fmt: skip
    write_extract(ROOT, "magicbricks_rates", "locality_type_rates", ["city", "locality", "property_type", "avg", "qoq_pct", "low", "high", "low_qoq_pct", "high_qoq_pct"], types,
                  document_sha256=_meta_hash(loc_hashes), document_url=url, method="embedded tabsData comparativeData per property type", validation=problems[:50], note=note)  # fmt: skip
    print(
        f"cards {len(cards)}, series rows {len(series)}, type rows {len(types)}, localities {len(loc_hashes)}, problems {len(problems)}"
    )


if __name__ == "__main__":
    main()
