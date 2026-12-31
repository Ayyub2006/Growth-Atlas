#!/usr/bin/env python3
"""Build web/data/promoters.json from MacPc's promoter batches (public GujRERA project pages) and Atlas's stored register.

Usage: build_promoter_rollup.py <dir-with-promoters_*.csv> [out.json] [--allow-shrink]
Every delivered batch is kept in /root/atlas-drops/promoter_batches (copy each new MacPc batch there first: /tmp is volatile). The build refuses to overwrite
the shipped JSON with a rollup that reads fewer promoters in any district.
Reads Atlas's projects READ-ONLY from the production database over ssh (published.project_public: public register data only). Nothing is written
to any database: the JSON is a derived, reviewable file shipped with the web build until the reviewed DB merge (ext_macpc) replaces it.
ponytail: a static JSON per release. Fine to a few thousand promoters (the file is under 1 MB); beyond that, or when batches arrive more often
than releases, switch to the ext_macpc table behind an API as in docs/platform/MACPC_INGEST_SPEC_20261127.md.
"""

import csv
import glob
import io
import json
import subprocess
import sys
from pathlib import Path

from atlas_platform.promoters import coverage_regressions, overflow_lists, rollup

SQL = (
    "COPY (SELECT reg_no, name, district, coalesce(locality_slug,''), coalesce(extract(year FROM start_date)::int::text,''), coalesce(ptype,'') "
    "FROM published.project_public) TO STDOUT WITH CSV"
)
AS_OF_SQL = (
    "SELECT to_char(as_of,'YYYY-MM-DD') FROM published.export_coverage WHERE source='gujrera'"
)


def psql(sql: str) -> str:
    cmd = f'docker exec -i realty-atlas-db-1 psql -U atlas -d atlas -At -c "{sql}"'
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "ucrscraper", cmd],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = Path(args[0])
    out = Path(args[1]) if len(args) > 1 else Path(__file__).parents[2] / "web" / "data" / "promoters.json"
    batch: list[dict] = []
    files = sorted(glob.glob(str(src / "promoters_*.csv")))
    for f in files:
        with open(f, newline="", encoding="utf-8") as fh:
            batch.extend(csv.DictReader(fh))
    projects = [
        {
            "reg_no": r[0],
            "name": r[1],
            "district": r[2].title(),
            "locality_slug": r[3] or None,
            "start_year": int(r[4]) if r[4] else None,
            "ptype": r[5],
        }
        for r in csv.reader(io.StringIO(psql(SQL)))
    ]
    as_of = psql(AS_OF_SQL).strip()
    data = rollup(batch, projects, as_of=as_of)
    if out.exists() and "--allow-shrink" not in sys.argv:
        bad = coverage_regressions(json.loads(out.read_text(encoding="utf-8")), data)
        if bad:
            print("refusing to overwrite: the rebuild reads fewer promoters than the shipped file (a batch file is missing?):\n  " + "\n  ".join(bad)
                  + "\nUse the durable batch dir /root/atlas-drops/promoter_batches (all delivered batches), or pass --allow-shrink on purpose.", file=sys.stderr)
            return 2
    full = rollup(batch, projects, as_of=as_of, keep_projects=10**6)
    extra = overflow_lists(full)
    extra_out = out.with_name("developer-projects.json")
    extra_out.write_text(json.dumps(extra, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(extra)} builders have more projects than the shipped cap -> {extra_out}")
    data["batches"] = len(files)
    data["source"] = "GujRERA public project pages, read by MacPc (public, no login)"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    d = data["districts"]
    print(
        f"{len(files)} batches, {len(batch)} rows -> {out} ({out.stat().st_size // 1024} KB); "
        + "; ".join(
            f"{k}: named {v['named']} withheld {v['withheld']} not read {v['not_read']} of {v['total']}"
            for k, v in d.items()
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
