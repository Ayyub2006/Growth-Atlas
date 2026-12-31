"""Asking price and rent levels per city from a hand-supplied listing file -> aggregated reference extract (no listing rows).

  extract_city_asking_levels.py <path-to-json>

The file (chandigarh_jaipur_kanpur_lucknow_thiruvananthapuram.json, 85,292 Square Yards / MagicBricks listings, snapshot 26-27 Nov 2026) was supplied by
Nash and collected by someone else. It holds seller names and phone numbers in descriptions: this script reads ONLY city, transaction type, property type,
price and area, writes counts and quantiles per group, and never writes a listing row, a seller field or a description. Price per sq ft is plausible-range
filtered (sale 800-100,000 rupees; monthly rent 3-500 rupees); groups under 20 usable listings are dropped.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
RANGE = {"Sale": (800, 100_000), "Rent": (3, 500)}
MIN_GROUP = 20


def quantile(sorted_values: list[float], q: float) -> float:
    return sorted_values[min(len(sorted_values) - 1, int(q * len(sorted_values)))]


def main() -> None:
    path = Path(sys.argv[1])
    data = json.loads(path.read_text())
    groups: dict[tuple, list[float]] = defaultdict(list)
    totals: dict[tuple, int] = defaultdict(int)
    for city, listings in data["data_by_city"].items():
        for r in listings:
            key = (city, r["transaction_type"], r["property_type"])
            totals[key] += 1
            area, price = r.get("area_sqft"), r.get("price_inr")
            low, high = RANGE.get(r["transaction_type"], (0, 0))
            if area and price and area > 0 and price > 0 and low <= price / area <= high:
                groups[key].append(price / area)
    rows = []
    for (city, transaction, kind), values in sorted(groups.items()):
        if len(values) < MIN_GROUP:
            continue
        values.sort()
        rows.append({"city": city, "transaction": transaction, "property_type": kind, "listings": totals[(city, transaction, kind)], "usable_listings": len(values),
                     "p25_rs_per_sqft": round(quantile(values, 0.25)), "median_rs_per_sqft": round(statistics.median(values)), "p75_rs_per_sqft": round(quantile(values, 0.75))})  # fmt: skip
    meta = data["metadata"]
    problems = (
        []
        if sum(r["listings"] for r in rows) > 0.9 * meta["total_unique_listings"]
        else ["groups cover under 90% of the file's listings"]
    )
    write_extract(ROOT, "city_listings", "asking_price_levels_5_cities", ["city", "transaction", "property_type", "listings", "usable_listings", "p25_rs_per_sqft", "median_rs_per_sqft", "p75_rs_per_sqft"], rows,
                  document_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), document_url=f"hand-supplied file {path.name} (updated_at {meta['updated_at']}; {meta['total_unique_listings']} listings, Square Yards and MagicBricks)",
                  method="median and quartiles of price / area per city, transaction and property type, plausible range only; aggregated, no listing rows", validation=problems,
                  note="ASKING prices and monthly rents per sq ft from a single snapshot (26-27 Nov 2026): a level, not a trend; do not compare with the RBI/NHB indices. Sale = total price / area; Rent = monthly rent / area. Personal fields in the source file (seller names, phone numbers in descriptions) were NOT read or stored.")  # fmt: skip
    print(f"{len(rows)} groups; problems {problems or 'none'}")


if __name__ == "__main__":
    main()
