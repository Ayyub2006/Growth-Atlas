"""Measure peak RSS of a full GujRERA stage+commit on a disposable database.

Usage (in the jobs container): python tools/bench_import.py data/acquired/<file>.csv
"""

import os
import resource
import sys
from datetime import date
from pathlib import Path

import psycopg

from atlas_platform import migrate
from atlas_platform.gujrera import import_gujrera
from atlas_platform.series import load_sources

BENCH_DB = "atlas_bench"


def main(path: str) -> None:
    admin = os.environ["TEST_ADMIN_URL"]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {BENCH_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {BENCH_DB}")
    dsn = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + "/" + BENCH_DB
    with psycopg.connect(dsn, autocommit=True) as conn:
        migrate.apply(conn)
        load_sources(conn, Path("seeds/sources.yaml"))
        base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rep = import_gujrera(conn, Path(path), date(2026, 11, 24))
        print(rep)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    size = Path(path).stat().st_size
    print(
        f"file_bytes={size} baseline_rss_mb={base / 1024:.0f} peak_rss_mb={peak / 1024:.0f} "
        f"delta_mb={(peak - base) / 1024:.0f} mb_per_file_mb={(peak - base) / size * 1024:.1f}"
    )


if __name__ == "__main__":
    main(sys.argv[1])
