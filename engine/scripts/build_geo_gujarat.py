"""Derive the Gujarat district/taluka reference from the GujRERA project CSV (names and codes only)."""

import collections
import csv
import re
import sys

import yaml


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


def main(csv_path: str, out_path: str) -> None:
    with open(csv_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    districts = collections.defaultdict(lambda: {"codes": collections.Counter(), "talukas": set()})
    for r in rows:
        name = r["district"].strip()
        if not name:
            continue
        districts[name]["codes"][r["dist_code"].strip()] += 1
        if r["taluka"].strip():
            districts[name]["talukas"].add(r["taluka"].strip())
    doc = {
        "state_code": "GJ",
        "state_name": "Gujarat",
        "source_derived": True,
        "unverified": True,
        "note": "Names and dist_codes derived from the GujRERA CSV of 2026-11-24; LGD codes not yet added.",
        "pin_prefixes": ["36", "37", "38", "39"],
        "districts": [
            {
                "id": f"GJ-{slug(name).upper()}",
                "name": name,
                "aliases": sorted({c for c in d["codes"] if c} | {name.replace(" ", "")}),
                "talukas": [
                    {"id": f"GJ-{slug(name).upper()}-{slug(t).upper()}", "name": t}
                    for t in sorted(d["talukas"])
                ],
            }
            for name, d in sorted(districts.items())
        ],
    }
    with open(out_path, "w") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True)
    print(
        len(doc["districts"]),
        "districts,",
        sum(len(d["talukas"]) for d in doc["districts"]),
        "talukas",
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
