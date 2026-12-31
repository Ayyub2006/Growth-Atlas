"""The staged daily request cap for the Jantri collector: start moderate, promote after clean days, demote after trouble."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

STAGE1_CAP = (
    10000  # raised from 6000, effective immediately (decision file amendment 2026-11-30, second)
)
STAGE2_CAP = 10000  # same ceiling as STAGE1 now; no higher tier requested
DEMOTED_CAP = 3000
PROMOTE_AFTER_DAYS = 7
DEMOTE_WINDOW_DAYS = 2  # trouble within the last 48 hours demotes


@dataclass(frozen=True)
class DayStat:
    day: date
    requests: int = 0
    errors: int = 0
    escalations: int = 0
    degraded: bool = False
    challenge: bool = False

    @property
    def clean(self) -> bool:
        return self.requests > 0 and not (
            self.errors or self.escalations or self.degraded or self.challenge
        )

    @property
    def serious(self) -> bool:
        return self.degraded or self.challenge or self.escalations >= 3


def daily_cap(history: list[DayStat], today: date) -> int:
    by_day = {d.day: d for d in history}
    recent = [
        by_day[today - timedelta(days=i)]
        for i in range(DEMOTE_WINDOW_DAYS + 1)
        if today - timedelta(days=i) in by_day
    ]
    if any(d.serious for d in recent):
        return DEMOTED_CAP
    last_week = [by_day.get(today - timedelta(days=i)) for i in range(1, PROMOTE_AFTER_DAYS + 1)]
    if all(d is not None and d.clean for d in last_week):
        return STAGE2_CAP
    return STAGE1_CAP


async def load_history(pool, today: date, days: int = 14) -> list[DayStat]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT day, requests, errors, escalations, degraded, challenge FROM jantri_day WHERE day >= %s",
            (today - timedelta(days=days),),
        )
        return [DayStat(*row) for row in await cur.fetchall()]


async def record_day(
    pool,
    day: date,
    *,
    requests: int,
    errors: int,
    escalations: int,
    degraded: bool,
    challenge: bool,
) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO jantri_day (day, requests, errors, escalations, degraded, challenge) VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (day) DO UPDATE SET requests = jantri_day.requests + EXCLUDED.requests, "
            "errors = jantri_day.errors + EXCLUDED.errors, escalations = jantri_day.escalations + EXCLUDED.escalations, "
            "degraded = jantri_day.degraded OR EXCLUDED.degraded, challenge = jantri_day.challenge OR EXCLUDED.challenge",
            (day, requests, errors, escalations, degraded, challenge),
        )
