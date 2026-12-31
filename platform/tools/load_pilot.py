"""Load every acquired pilot file into the live DB and print the Ahmedabad coverage report.

Each import goes stage -> guard report -> commit (Plan 1 Task 8). Re-running is idempotent:
same-file batches are blocked and only re-observed.
Usage (jobs container): python tools/load_pilot.py
"""

import csv
import io
from datetime import date
from pathlib import Path

import yaml

from atlas_platform import db, importer, migrate
from atlas_platform.gujrera import import_gujrera
from atlas_platform.locality import seed_gazetteer
from atlas_platform.report import coverage_all
from atlas_platform.series import import_series, load_published_stats, load_sources

ACQ = Path("data/acquired")
AS_OF = date(
    2026, 11, 24
)  # file RECEIPT date of the undated Drive snapshot: date_basis='acquired_only'


def split_drive_sample(src: Path) -> dict[str, Path]:
    """The Drive file mixes two families; write one file per source_platform."""
    out: dict[str, Path] = {}
    with src.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    fields = [f for f in rows[0] if f != "seller_name"]  # contact-like column never staged
    for platform, sid in (("SquareYards", "square_yards"), ("MagicBricks", "magicbricks")):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(r for r in rows if r["source_platform"] == platform)
        path = ACQ / f"drive_sample_{sid}.csv"
        path.write_text(buf.getvalue(), encoding="utf-8")
        out[sid] = path
    return out


def main() -> None:
    with db.connect() as conn:
        conn.execute("SELECT 1")
        migrate.apply(conn)
        load_sources(conn, Path("seeds/sources.yaml"))
        seed_gazetteer(conn, Path("seeds/gazetteer/ahmedabad.yaml"))
        conn.commit()
        series = [
            (
                "seeds/data/nhb_residex_assessment_hpi_annexure3_fy25.csv",
                "nhb_residex",
                "lender_valuation_index",
                "nhb_ar_fy25",
            ),
            (
                "seeds/data/rbi_hpi_18cities_base2022_23.csv",
                "rbi_hpi",
                "registered_txn_index",
                "2022-23",
            ),
        ]
        for path, sid, measure, base in series:
            rep = import_series(conn, Path(path), sid, measure, base)
            conn.commit()
            print(f"series {sid}: {rep}")
        print(f"published stats: {load_published_stats(conn, Path('seeds/published_stats.yaml'))}")
        conn.commit()
        rep = import_gujrera(conn, ACQ / "gujrera_gujarat_projects_2026-11-24.csv", AS_OF)
        conn.commit()
        print(f"gujrera: {rep}")
        mappings = {
            s["id"]: s["routes"]["mapping"]
            for s in yaml.safe_load(Path("seeds/sources.yaml").read_text())["sources"]
            if "mapping" in s.get("routes", {})
        }
        drive = ACQ / "drive_sample.csv"
        if drive.exists():
            for sid, path in split_drive_sample(drive).items():
                rep = importer.stage(
                    conn,
                    path,
                    sid,
                    mappings[sid],
                    AS_OF,
                    "load_pilot",
                    date_basis="acquired_only",  # Nash's Drive files carry no collection date
                    acquired_at=AS_OF,
                )
                conn.commit()
                print(f"stage {sid}: {rep}")
                if not rep.blocked_reason and rep.batch_id:
                    rep = importer.commit(conn, rep.batch_id)
                    conn.commit()
                    print(f"commit {sid}: {rep}")
        for (ptype, basis), cov in coverage_all(conn, "Ahmedabad").items():
            print(
                f"COVERAGE {ptype}/{basis} known={cov.localities_known} "
                f"with_data={cov.localities_with_data} tiers={cov.tiers} "
                f"share={cov.share_range_or_better:.3f} gate={cov.gate_passed}"
            )


if __name__ == "__main__":
    main()
