"""The scheduled ads job (Plan 3 A8), run by the `ads-maint` Compose service (no host cron).

Each cycle: (1) create the next months' ad_event partitions, (2) roll up yesterday and today
(IST), (3) purge per-session frequency counters older than two days. Every run is recorded in
ads.job_run. A failure logs `ALERT ads_maint_failed ...` (grep-able / alertable) and the loop
retries after RETRY_S. The Compose healthcheck is `--check`: healthy while the last successful run
is younger than HEALTH_MAX_AGE_S.

    python -m atlas_platform.ads.maint --loop      # service
    python -m atlas_platform.ads.maint --once      # one cycle (exit 1 on failure)
    python -m atlas_platform.ads.maint --check     # healthcheck (exit 1 when stale)
"""

import json
import logging
import sys
import time
from datetime import UTC, date, datetime, timedelta

import psycopg

from atlas_platform import db
from atlas_platform.ads import rollup

log = logging.getLogger("atlas.ads.maint")
JOB = "ads-maint"
PARTITION_MONTHS_AHEAD = 3  # this month plus three more
INTERVAL_S = 3600
RETRY_S = 300
HEALTH_MAX_AGE_S = 2 * INTERVAL_S
SESSION_KEEP_DAYS = 2
IST = timedelta(hours=5, minutes=30)


def today_ist() -> date:
    return (datetime.now(UTC) + IST).date()


def _work(conn: psycopg.Connection, today: date) -> dict:
    created = conn.execute(
        "SELECT ads.ensure_event_partitions(%s, %s)",
        (today.replace(day=1), PARTITION_MONTHS_AHEAD + 1),
    ).fetchone()[0]
    rows = sum(rollup.rollup_day(conn, d) for d in (today - timedelta(days=1), today))
    purged = conn.execute(
        "WITH d AS (DELETE FROM ads.session_served WHERE day < %s RETURNING 1) SELECT count(*) FROM d",
        (today - timedelta(days=SESSION_KEEP_DAYS),),
    ).fetchone()[0]
    holds = conn.execute(
        "WITH d AS (DELETE FROM ads.serve_hold WHERE expires_at < now() - interval '1 hour'"
        " RETURNING 1) SELECT count(*) FROM d"
    ).fetchone()[0]
    return {
        "partitions_created": created,
        "rollup_rows": rows,
        "sessions_purged": purged,
        "holds_purged": holds,
    }


def run_once(conn: psycopg.Connection, today: date | None = None) -> dict:
    """One cycle, recorded in ads.job_run. Re-raises after recording a failure."""
    today = today or today_ist()
    started = datetime.now(UTC)
    try:
        with conn.transaction():
            stats = _work(conn, today)
    except Exception as exc:
        detail = {"error": f"{type(exc).__name__}: {exc}", "today": str(today)}
        conn.execute(
            "INSERT INTO ads.job_run (job, started_at, ok, detail) VALUES (%s, %s, false, %s::jsonb)",
            (JOB, started, json.dumps(detail)),
        )
        raise
    conn.execute(
        "INSERT INTO ads.job_run (job, started_at, ok, detail) VALUES (%s, %s, true, %s::jsonb)",
        (JOB, started, json.dumps({**stats, "today": str(today)})),
    )
    return stats


def healthy(conn: psycopg.Connection, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    row = conn.execute(
        "SELECT max(finished_at) FROM ads.job_run WHERE job = %s AND ok", (JOB,)
    ).fetchone()
    return bool(row[0]) and (now - row[0]).total_seconds() <= HEALTH_MAX_AGE_S


def serve_forever(connect, interval_s: int = INTERVAL_S, retry_s: int = RETRY_S, sleep=time.sleep):
    """Run forever. `connect()` returns an autocommit connection used as a context manager (a fresh one per
    cycle, closed at the end of it, so a restarted database heals itself and nothing leaks). A failed cycle logs an ALERT and retries sooner."""
    while True:
        wait = interval_s
        try:
            with connect() as conn:  # always closed, also when the cycle fails
                stats = run_once(conn)
            log.info("ads_maint_ok %s", json.dumps(stats))
        except Exception as exc:  # noqa: BLE001 - the loop must survive and shout
            log.error("ALERT ads_maint_failed: %s: %s", type(exc).__name__, exc)
            wait = retry_s
        sleep(wait)


def _connect() -> psycopg.Connection:
    return db.connect(autocommit=True)


def main(argv: list[str]) -> int:
    logging.basicConfig(
        level=logging.INFO, format='{"t":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}'
    )
    mode = argv[0] if argv else "--once"
    if mode == "--loop":
        serve_forever(_connect)
        return 0
    with _connect() as conn:
        if mode == "--check":
            return 0 if healthy(conn) else 1
        try:
            print(json.dumps(run_once(conn)))
        except Exception as exc:  # noqa: BLE001
            log.error("ALERT ads_maint_failed: %s: %s", type(exc).__name__, exc)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
