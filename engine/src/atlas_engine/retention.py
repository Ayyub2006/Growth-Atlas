"""Retention. Snapshots and records are the asset and are never pruned; the request log is."""

from __future__ import annotations

from datetime import datetime, timedelta

from psycopg_pool import AsyncConnectionPool


async def prune_request_log(pool: AsyncConnectionPool, *, days: int, now: datetime) -> int:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM request_log WHERE at < %s", (now - timedelta(days=days),)
        )
        return cur.rowcount
