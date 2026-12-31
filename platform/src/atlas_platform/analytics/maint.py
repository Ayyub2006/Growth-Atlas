"""The scheduled analytics job (Plan 3 Task 7c), run by the `analytics-maint` Compose service.

Each cycle: (1) create the next months' event partitions, (2) roll up yesterday and today (IST),
(3) purge raw events older than 13 months and daily salts older than two days. Every run is recorded
in analytics.job_run. A failure logs `ALERT analytics_maint_failed ...` (grep-able) and the loop
retries after RETRY_S. The Compose healthcheck is `--check`: healthy while the last successful run
is younger than HEALTH_MAX_AGE_S.

    python -m atlas_platform.analytics.maint --loop      # service
    python -m atlas_platform.analytics.maint --once      # one cycle (exit 1 on failure)
    python -m atlas_platform.analytics.maint --check     # healthcheck (exit 1 when stale)
"""

import json
import logging
import sys
import time
from datetime import UTC, date, datetime, timedelta

import psycopg

from atlas_platform import db
from atlas_platform.analytics import rollup
from atlas_platform.analytics.identity import today_ist

log = logging.getLogger("atlas.analytics.maint")
JOB = "analytics-maint"
PARTITION_MONTHS_AHEAD = 3
INTERVAL_S = 3600
RETRY_S = 300
HEALTH_MAX_AGE_S = 2 * INTERVAL_S


def _work(conn: psycopg.Connection, today: date) -> dict:
    created = conn.execute(
        "SELECT analytics.ensure_event_partitions(%s, %s)",
        (today.replace(day=1), PARTITION_MONTHS_AHEAD + 1),
    ).fetchone()[0]
    rows = sum(rollup.run(conn, d) for d in (today - timedelta(days=1), today))
    purged = conn.execute("SELECT analytics.purge(%s)", (today,)).fetchone()[0]
    tombstones = conn.execute("SELECT analytics.purge_forgotten()").fetchone()[0]
    return {
        "partitions_created": created,
        "rollup_rows": rows,
        "events_purged": purged,
        "tombstones_purged": tombstones,
    }


def run_once(conn: psycopg.Connection, today: date | None = None) -> dict:
    """One cycle, recorded in analytics.job_run. Re-raises after recording a failure."""
    today = today or today_ist()
    started = datetime.now(UTC)
    try:
        with conn.transaction():
            stats = _work(conn, today)
    except Exception as exc:
        detail = {"error": type(exc).__name__, "today": str(today)}
        conn.execute(
            "INSERT INTO analytics.job_run (job, started_at, ok, detail) VALUES (%s, %s, false, %s::jsonb)",
            (JOB, started, json.dumps(detail)),
        )
        raise
    conn.execute(
        "INSERT INTO analytics.job_run (job, started_at, ok, detail) VALUES (%s, %s, true, %s::jsonb)",
        (JOB, started, json.dumps({**stats, "today": str(today)})),
    )
    return stats


def healthy(conn: psycopg.Connection, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    row = conn.execute(
        "SELECT max(finished_at) FROM analytics.job_run WHERE job = %s AND ok", (JOB,)
    ).fetchone()
    return bool(row[0]) and (now - row[0]).total_seconds() <= HEALTH_MAX_AGE_S


def serve_forever(connect, interval_s: int = INTERVAL_S, retry_s: int = RETRY_S, sleep=time.sleep):
    """Run forever with a fresh connection per cycle; a failed cycle logs an ALERT and retries sooner."""
    while True:
        wait = interval_s
        try:
            with connect() as conn:
                stats = run_once(conn)
            log.info("analytics_maint_ok %s", json.dumps(stats))
        except Exception as exc:  # noqa: BLE001 - the loop must survive and shout
            log.error("ALERT analytics_maint_failed: %s", type(exc).__name__)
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
            log.error("ALERT analytics_maint_failed: %s", type(exc).__name__)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
