"""Build the search CSV `project-gujrera --search-csv` needs to fill `project.rera_no` (ERR-024).

  build_gujrera_search_csv.py <promoters_dir> <out.csv>

Reads every promoters_*.csv the promoter lookup has written (docs/promoters/ in the repo, or the running output
directory) and keeps one row per matched project: its internal id (prj_reg_id, the search CSV's "entity_id") and
the public registration number the promoter script already captured (reg_no) from GujRERA's own page. No new
requests: this is the data we already hold, just reshaped into the format load_search_csv() expects.
"""

from __future__ import annotations

import csv
import sys
from collections.abc import Iterable
from pathlib import Path

HEADER = ["entity_id", "reg_no", "district", "taluka", "dist_code", "pin_code"]


def build_rows(promoter_csvs: Iterable[Path]) -> list[dict]:
    seen: dict[str, dict] = {}
    for path in sorted(promoter_csvs):
        with Path(path).open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                entity_id = row.get("prj_reg_id")
                if (
                    entity_id
                    and row.get("matched") == "True"
                    and row.get("reg_no")
                    and entity_id not in seen
                ):
                    seen[entity_id] = {
                        "entity_id": entity_id,
                        "reg_no": row["reg_no"],
                        "district": "",
                        "taluka": "",
                        "dist_code": "",
                        "pin_code": "",
                    }
    return list(seen.values())


def main(argv: list[str]) -> None:
    promoters_dir, out_path = Path(argv[0]), Path(argv[1])
    rows = build_rows(promoters_dir.glob("promoters_*.csv"))
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows written to {out_path}")


if __name__ == "__main__":
    main(sys.argv[1:])
