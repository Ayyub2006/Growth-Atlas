"""State-name crosswalk across every state-level extract -> extract `crosswalk/state_names`.

  build_state_crosswalk.py

Each source spells states its own way (NCT Delhi / Delhi (UT) / Delhi, Jammu & Kashmir / Jammu and Kashmir, ...). The crosswalk maps every spelling found
in the extracts to one canonical name with its ISO 3166-2:IN code and a kind (state, ut, aggregate, region, unallocated). A name that is not in the table
makes the script fail, so a new spelling can never slip into a drop unmapped.
"""

from __future__ import annotations

import csv
import glob
import hashlib
import sys
from pathlib import Path

from atlas_engine.reference.extracts import write_extract

ROOT = Path(__file__).resolve().parent.parent / "extracts"
SOURCES = {  # extract prefix -> state column
    "nhb_tp/state_ihl_outstanding": "name", "nhb_tp/state_ihl_disbursement": "name", "nhb_tp/state_hfc_disbursement_urban_rural": "name",
    "nhb_credit/state_ihl_outstanding_2024_09_30": "state", "rbi/per_capita_nsdp_constant_prices": "state", "rbi/urban_population_census": "state",
    "rbi/construction_gsva_current_prices": "state", "rbi/state_finances_property_revenue": "state", "pmay/pmay_u_city_wise_progress": "state",
    "parliament/smart_cities_projects_by_city": "state", "parliament/metro_projects_status_june_2026": "state",
}  # fmt: skip
CANONICAL = {  # canonical name -> (ISO 3166-2:IN, kind)
    "Andhra Pradesh": ("IN-AP", "state"), "Arunachal Pradesh": ("IN-AR", "state"), "Assam": ("IN-AS", "state"), "Bihar": ("IN-BR", "state"), "Chhattisgarh": ("IN-CT", "state"),
    "Goa": ("IN-GA", "state"), "Gujarat": ("IN-GJ", "state"), "Haryana": ("IN-HR", "state"), "Himachal Pradesh": ("IN-HP", "state"), "Jharkhand": ("IN-JH", "state"),
    "Karnataka": ("IN-KA", "state"), "Kerala": ("IN-KL", "state"), "Madhya Pradesh": ("IN-MP", "state"), "Maharashtra": ("IN-MH", "state"), "Manipur": ("IN-MN", "state"),
    "Meghalaya": ("IN-ML", "state"), "Mizoram": ("IN-MZ", "state"), "Nagaland": ("IN-NL", "state"), "Odisha": ("IN-OR", "state"), "Punjab": ("IN-PB", "state"),
    "Rajasthan": ("IN-RJ", "state"), "Sikkim": ("IN-SK", "state"), "Tamil Nadu": ("IN-TN", "state"), "Telangana": ("IN-TG", "state"), "Tripura": ("IN-TR", "state"),
    "Uttar Pradesh": ("IN-UP", "state"), "Uttarakhand": ("IN-UT", "state"), "West Bengal": ("IN-WB", "state"),
    "Andaman and Nicobar Islands": ("IN-AN", "ut"), "Chandigarh": ("IN-CH", "ut"), "Dadra and Nagar Haveli and Daman and Diu": ("IN-DH", "ut"), "Delhi": ("IN-DL", "ut"),
    "Jammu and Kashmir": ("IN-JK", "ut"), "Ladakh": ("IN-LA", "ut"), "Lakshadweep": ("IN-LD", "ut"), "Puducherry": ("IN-PY", "ut"),
}  # fmt: skip
ALIASES = {
    "Andaman & Nicobar Islands": "Andaman and Nicobar Islands", "A&N Island (UT)": "Andaman and Nicobar Islands", "Andaman & Nicobar Island": "Andaman and Nicobar Islands",
    "Chandigarh (UT)": "Chandigarh", "Delhi (UT)": "Delhi", "NCT Delhi": "Delhi", "Jammu & Kashmir": "Jammu and Kashmir", "Ladakh (UT)": "Ladakh", "Puducherry (UT)": "Puducherry",
    "Dadra & NH and Daman & Diu": "Dadra and Nagar Haveli and Daman and Diu", "UT of DNH & DD": "Dadra and Nagar Haveli and Daman and Diu",
    "Dadra and Nagar Haveli": "Dadra and Nagar Haveli and Daman and Diu", "Daman and Diu": "Dadra and Nagar Haveli and Daman and Diu", "Dadra & Nagar Haveli": "Dadra and Nagar Haveli and Daman and Diu", "Daman & Diu": "Dadra and Nagar Haveli and Daman and Diu",
}  # fmt: skip
NOT_STATES = {  # spelling -> kind
    "ALL INDIA": "aggregate", "All India Total": "aggregate", "All States/UT": "aggregate", "All-India per capita NNI": "aggregate", "Total": "aggregate",
    "East Total": "region", "North Total": "region", "South Total": "region", "West Total": "region", "North-East Total^": "region",
    "HLs not allotted to any State": "unallocated", "HLs not allotted to any State*": "unallocated",
}  # fmt: skip
NOTES = {
    "Dadra & Nagar Haveli": "historical separate UT (merged in 2020)",
    "Daman & Diu": "historical separate UT (merged in 2020)",
    "All States/UT": "RBI State Finances aggregate: not the exact sum of its state rows",
}


def main() -> None:
    found: dict[str, set[str]] = {}
    shas = []
    for prefix, column in SOURCES.items():
        path = Path(glob.glob(str(ROOT / f"{prefix}_*.csv"))[0])
        shas.append(hashlib.sha256(path.read_bytes()).hexdigest())
        with path.open(newline="") as fh:
            for row in csv.DictReader(fh):
                if row[column].strip():
                    found.setdefault(row[column].strip(), set()).add(prefix.split("/")[1])
    rows, unmapped = [], []
    for name in sorted(found):
        canonical = ALIASES.get(name, name)
        if name in NOT_STATES:
            rows.append(
                {
                    "source_name": name,
                    "canonical_name": "",
                    "iso_3166_2": "",
                    "kind": NOT_STATES[name],
                    "used_in": ";".join(sorted(found[name])),
                    "note": NOTES.get(name, ""),
                }
            )
        elif canonical in CANONICAL:
            code, kind = CANONICAL[canonical]
            rows.append(
                {
                    "source_name": name,
                    "canonical_name": canonical,
                    "iso_3166_2": code,
                    "kind": kind,
                    "used_in": ";".join(sorted(found[name])),
                    "note": NOTES.get(name, ""),
                }
            )
        else:
            unmapped.append(name)
    if unmapped:
        sys.exit(f"UNMAPPED state names (add to the crosswalk): {unmapped}")
    write_extract(ROOT, "crosswalk", "state_names", ["source_name", "canonical_name", "iso_3166_2", "kind", "used_in", "note"], rows, document_sha256=hashlib.sha256("".join(shas).encode()).hexdigest(),
                  document_url="derived from the state columns of the extracts listed in used_in", method="explicit alias table; script fails on any unmapped spelling", validation=[],
                  note="Join every state-level extract through source_name -> canonical_name / iso_3166_2. kind=state or ut are real places; aggregate, region and unallocated are not states and must be excluded from rankings.")  # fmt: skip
    print(
        f"{len(rows)} spellings mapped; {sum(r['kind'] in ('state', 'ut') for r in rows)} state/UT spellings; {len({r['canonical_name'] for r in rows if r['canonical_name']})} canonical places"
    )


if __name__ == "__main__":
    main()
