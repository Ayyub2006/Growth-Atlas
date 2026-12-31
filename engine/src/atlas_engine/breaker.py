"""Host-level circuit breaker shared by every process through Postgres.

Opens after repeated blocks, probes once after a cooldown, doubles the cooldown
on a failed probe. It never tries to get around a block.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

from psycopg_pool import AsyncConnectionPool

from atlas_engine.blocks import FAILURE_KINDS, SUCCESS_KINDS

BASE_COOLDOWN = 3600
MAX_COOLDOWN = 86400
PROBE_TIMEOUT = 600
DEFAULT_THRESHOLD = 3

BreakerState = Literal["closed", "open", "half_open"]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Breaker:
    def __init__(self, pool: AsyncConnectionPool, *, clock: Callable[[], datetime] = _utc_now):
        self._pool = pool
        self._clock = clock

    async def _locked_row(self, conn, host: str, *, create: bool):
        if create:
            await conn.execute(
                "INSERT INTO breaker (host) VALUES (%s) ON CONFLICT (host) DO NOTHING", (host,)
            )
        cur = await conn.execute(
            "SELECT state, streak, cooldown_seconds, opened_at, probing_since "
            "FROM breaker WHERE host = %s FOR UPDATE",
            (host,),
        )
        return await cur.fetchone()

    async def allow(self, host: str) -> bool:
        now = self._clock()
        async with self._pool.connection() as conn:
            row = await self._locked_row(conn, host, create=False)
            if row is None:
                return True
            state, _streak, cooldown, opened_at, probing_since = row
            if state == "closed":
                return True
            if state == "open" and now >= opened_at + timedelta(seconds=cooldown):
                await self._set_probing(conn, host, now)
                return True
            if state == "probing" and now >= probing_since + timedelta(seconds=PROBE_TIMEOUT):
                await self._set_probing(conn, host, now)
                return True
            return False

    async def _set_probing(self, conn, host: str, now: datetime) -> None:
        await conn.execute(
            "UPDATE breaker SET state = 'probing', probing_since = %s WHERE host = %s", (now, host)
        )

    async def record(self, host: str, kind: str, *, threshold: int = DEFAULT_THRESHOLD) -> None:
        if kind not in SUCCESS_KINDS | FAILURE_KINDS:
            return
        now = self._clock()
        async with self._pool.connection() as conn:
            state, streak, cooldown, _opened, _probing = await self._locked_row(
                conn, host, create=True
            )
            if kind in SUCCESS_KINDS:
                if state == "probing":
                    await self._close(conn, host)
                elif state == "closed" and streak:
                    await conn.execute("UPDATE breaker SET streak = 0 WHERE host = %s", (host,))
                return
            if state == "probing":
                doubled = min(cooldown * 2, MAX_COOLDOWN)
                await self._open(conn, host, now, doubled)
            elif state == "closed":
                if streak + 1 >= threshold:
                    await self._open(conn, host, now, BASE_COOLDOWN)
                else:
                    await conn.execute(
                        "UPDATE breaker SET streak = streak + 1 WHERE host = %s", (host,)
                    )

    async def _open(self, conn, host: str, now: datetime, cooldown: int) -> None:
        await conn.execute(
            "UPDATE breaker SET state = 'open', streak = 0, cooldown_seconds = %s, "
            "opened_at = %s, probing_since = NULL WHERE host = %s",
            (cooldown, now, host),
        )

    async def _close(self, conn, host: str) -> None:
        await conn.execute(
            "UPDATE breaker SET state = 'closed', streak = 0, cooldown_seconds = %s, "
            "opened_at = NULL, probing_since = NULL WHERE host = %s",
            (BASE_COOLDOWN, host),
        )

    async def state(self, host: str) -> BreakerState:
        now = self._clock()
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT state, cooldown_seconds, opened_at FROM breaker WHERE host = %s", (host,)
            )
            row = await cur.fetchone()
        if row is None or row[0] == "closed":
            return "closed"
        if row[0] == "probing":
            return "half_open"
        return "half_open" if now >= row[2] + timedelta(seconds=row[1]) else "open"
