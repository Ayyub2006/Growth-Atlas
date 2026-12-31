"""Database probes for the supervisor: how much work remains, how much progress was made, why the last run stopped."""

from __future__ import annotations

from atlas_engine.supervisor.jobs import JobSpec


class SqlProbe:
    def __init__(self, pool):
        self._pool = pool

    async def _scalar(self, sql: str):
        async with self._pool.connection() as conn:
            cur = await conn.execute(sql)
            row = await cur.fetchone()
        return row[0] if row else None

    async def __call__(self, spec: JobSpec) -> tuple[int, int]:
        return int(await self._scalar(spec.remaining_sql) or 0), int(
            await self._scalar(spec.progress_sql) or 0
        )

    async def stop(self, spec: JobSpec) -> str | None:
        return str(await self._scalar(spec.stop_sql) or "") or None if spec.stop_sql else None
