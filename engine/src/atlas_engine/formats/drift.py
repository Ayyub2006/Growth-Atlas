"""Drift detection: did the source's markup quietly change?

Per RUN per source (not per page): each canonical field's fill rate is compared with the trailing
median of the last 10 comparable runs. Judged only with >= 10 cards now and >= 5 prior runs, so a
cold start or a small page never raises an alarm. Title/link/price collapsing is `block`; everything
else is `warn`. A shift to a later fallback selector is a `warn`.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from atlas_engine.config import CANONICAL_FIELDS

MIN_CARDS = 10
MIN_HISTORY = 5
HISTORY_WINDOW = 10
DROP_RATIO = 0.5
NORMALLY_PRESENT = 0.2
ABSOLUTE_FLOOR = 0.2
STRONGLY_PRESENT = 0.5
SHIFT_SHARE = 0.5
BLOCK_FIELDS = frozenset({"title", "link", "price"})


@dataclass(frozen=True)
class DriftWarning:
    field: str
    code: str
    severity: str
    detail: str = ""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _mode(counts: Mapping[str, int]) -> tuple[int, float] | None:
    total = sum(counts.values())
    if not total:
        return None
    index, n = max(counts.items(), key=lambda item: (item[1], -int(item[0])))
    return int(index), n / total


class DriftMonitor:
    def __init__(self, pool: AsyncConnectionPool, *, clock: Callable[[], datetime] = _utc_now):
        self._pool = pool
        self._clock = clock

    async def observe(
        self,
        source_id: str,
        run_id: int,
        cards: int,
        filled: Mapping[str, int],
        winners: Mapping[str, Mapping[int, int]],
    ) -> list[DriftWarning]:
        rates = {name: (filled.get(name, 0) / cards if cards else 0.0) for name in CANONICAL_FIELDS}
        stored_winners = {
            f: {str(i): n for i, n in counts.items()} for f, counts in winners.items()
        }
        prior = await self._prior(source_id)
        warnings: list[DriftWarning] = []
        if cards == 0 and len(prior) >= MIN_HISTORY:
            warnings = [
                DriftWarning(
                    "cards",
                    "zero_cards",
                    "block",
                    f"no cards extracted although {len(prior)} earlier runs had {MIN_CARDS} or more",
                )
            ]
        elif cards >= MIN_CARDS and len(prior) >= MIN_HISTORY:
            warnings = [
                *self._fill_drops(rates, prior),
                *self._selector_shifts(stored_winners, prior),
            ]
        await self._store(source_id, run_id, cards, rates, stored_winners, warnings)
        return warnings

    async def _prior(self, source_id: str) -> list[tuple[dict, dict]]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT fill_rates, winners FROM drift_observation WHERE source_id = %s AND cards >= %s "
                'AND NOT (warnings @> \'[{"severity": "block"}]\'::jsonb) '
                "ORDER BY observed_at DESC, id DESC LIMIT %s",
                (source_id, MIN_CARDS, HISTORY_WINDOW),
            )
            return list(await cur.fetchall())

    @staticmethod
    def _fill_drops(
        rates: Mapping[str, float], prior: list[tuple[dict, dict]]
    ) -> list[DriftWarning]:
        found = []
        for name in CANONICAL_FIELDS:
            history = [p[0][name] for p in prior if name in p[0]]
            if not history:
                continue
            median = statistics.median(history)
            rate = rates[name]
            dropped = rate < DROP_RATIO * median or (
                median >= STRONGLY_PRESENT and rate < ABSOLUTE_FLOOR
            )
            if median >= NORMALLY_PRESENT and dropped:
                severity = "block" if name in BLOCK_FIELDS else "warn"
                found.append(
                    DriftWarning(
                        name,
                        "fill_rate_drop",
                        severity,
                        f"fill rate {rate:.2f} vs trailing median {median:.2f}",
                    )
                )
        return found

    @staticmethod
    def _selector_shifts(winners: Mapping[str, Mapping[str, int]], prior: list[tuple[dict, dict]]):
        found = []
        for name, counts in winners.items():
            now = _mode(counts)
            before = next((_mode(p[1][name]) for p in prior if p[1].get(name)), None)
            if now and before and now[0] != before[0] and now[1] >= SHIFT_SHARE:
                found.append(
                    DriftWarning(
                        name,
                        "selector_fallback_shift",
                        "warn",
                        f"winning selector moved from #{before[0]} to #{now[0]}",
                    )
                )
        return found

    async def _store(self, source_id, run_id, cards, rates, winners, warnings) -> None:
        payload = [
            {"field": w.field, "code": w.code, "severity": w.severity, "detail": w.detail}
            for w in warnings
        ]
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO drift_observation (source_id, run_id, observed_at, cards, fill_rates, "
                "winners, warnings) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    source_id,
                    run_id,
                    self._clock(),
                    cards,
                    Jsonb(rates, dumps=json.dumps),
                    Jsonb(winners, dumps=json.dumps),
                    Jsonb(payload, dumps=json.dumps),
                ),
            )
