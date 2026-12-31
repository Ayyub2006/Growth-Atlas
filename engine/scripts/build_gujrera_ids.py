"""Build the priority-ordered GujRERA id list from the project CSV (ids only, nothing personal)."""

import csv
import sys

PRIORITY_AREAS = ("bopal", "shela", "gota", "chandkheda")  # 'south bopal' contains 'bopal'
CITY_ORDER = ("ahmedabad", "gandhinagar", "vadodara", "surat", "rajkot")


def rank(row: dict) -> tuple[int, int, int]:
    district = row["district"].strip().lower()
    text = f"{row['address']} {row['project_name']}".lower()
    city = CITY_ORDER.index(district) if district in CITY_ORDER else len(CITY_ORDER)
    area = 0 if district == "ahmedabad" and any(a in text for a in PRIORITY_AREAS) else 1
    return city, area, int(row["entity_id"])


def main(csv_path: str, out_path: str) -> None:
    with open(csv_path, newline="", encoding="utf-8") as fh:
        rows = sorted(csv.DictReader(fh), key=rank)
    ids = [r["entity_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate entity ids in the CSV")
    with open(out_path, "w") as fh:
        fh.write("\n".join(ids) + "\n")
    print(f"{len(ids)} ids written")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
