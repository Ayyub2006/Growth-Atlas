"""Run summaries computed from the request log."""

from __future__ import annotations

from dataclasses import dataclass

from psycopg_pool import AsyncConnectionPool


@dataclass(frozen=True)
class RunSummary:
    run_id: int
    source_id: str
    mode: str
    requests: int
    counts: dict[str, int]
    bytes: int
    p50_ms: float
    p95_ms: float
    req_per_min: float
    stopped_reason: str
    records_saved: int
    parse_errors: int
    urls_refused: int = 0
    projected: int = 0
    drift_warnings: int = 0


async def summarize(pool: AsyncConnectionPool, run_id: int) -> RunSummary:
    async with pool.connection() as conn:
        run = await (
            await conn.execute(
                "SELECT source_id, mode, started_at, ended_at, stopped_reason, records_saved, "
                "parse_errors, urls_refused, projected, drift_warnings FROM run WHERE id = %s",
                (run_id,),
            )
        ).fetchone()
        kinds = await (
            await conn.execute(
                "SELECT kind, count(*) FROM request_log WHERE run_id = %s GROUP BY kind", (run_id,)
            )
        ).fetchall()
        stats = await (
            await conn.execute(
                "SELECT coalesce(sum(bytes), 0), "
                "coalesce(percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms) "
                "FILTER (WHERE total_ms > 0), 0), "
                "coalesce(percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms) "
                "FILTER (WHERE total_ms > 0), 0) FROM request_log WHERE run_id = %s",
                (run_id,),
            )
        ).fetchone()
    source_id, mode, started, ended, reason, saved, parse_errors, refused, projected, drift = run
    counts = {kind: int(n) for kind, n in kinds}
    requests = sum(counts.values())
    minutes = (ended - started).total_seconds() / 60 if ended and started else 0
    return RunSummary(
        run_id=run_id,
        source_id=source_id,
        mode=mode,
        requests=requests,
        counts=counts,
        bytes=int(stats[0]),
        p50_ms=float(stats[1]),
        p95_ms=float(stats[2]),
        req_per_min=requests / minutes if minutes > 0 else 0.0,
        stopped_reason=reason or "",
        records_saved=saved,
        parse_errors=parse_errors,
        urls_refused=refused,
        projected=projected,
        drift_warnings=drift,
    )
