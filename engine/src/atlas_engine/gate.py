"""Access gate: consent state, access-decision files, probe and daily limits.

Every fetch reserves a slot here first. Reservations are single atomic SQL
statements so several processes can never exceed a limit.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import Path
from typing import Literal, NamedTuple

import yaml
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict, ValidationError

from atlas_engine.config import ConsentStatus, SourceConfig


class Mode(Enum):
    FULL = "full"
    PROBE = "probe"


class GateDecision(NamedTuple):
    allowed: bool
    mode: Mode | None
    reason: str


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    source: str
    approved_on: date
    expires: date
    rate_seconds: float
    contacts: Literal["drop", "vault"]
    approver: str
    evidence: str


def load_decision(path: Path) -> Decision:
    text = Path(path).read_text()
    parts = text.split("---", 2)
    if len(parts) < 3 or parts[0].strip():
        raise ValueError(f"{path}: missing front matter")
    try:
        return Decision(**yaml.safe_load(parts[1]))
    except (ValidationError, TypeError) as exc:
        raise ValueError(f"{path}: invalid decision file: {exc}") from exc


def _utc_now() -> datetime:
    return datetime.now(UTC)


_RESERVE_PROBE = """
INSERT INTO gate_usage (source_id, day, probe_count) VALUES (%s, %s, 1)
ON CONFLICT (source_id, day) DO UPDATE SET probe_count = gate_usage.probe_count + 1
WHERE gate_usage.probe_count < %s
RETURNING probe_count
"""
_RESERVE_FETCH = """
INSERT INTO gate_usage (source_id, day, fetch_count) VALUES (%s, %s, 1)
ON CONFLICT (source_id, day) DO UPDATE SET fetch_count = gate_usage.fetch_count + 1
WHERE gate_usage.fetch_count < %s
RETURNING fetch_count
"""


class AccessGate:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        *,
        root: Path,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self._pool = pool
        self._root = Path(root)
        self._clock = clock

    async def reserve(self, src: SourceConfig) -> GateDecision:
        if src.consent in (ConsentStatus.BLOCKED, ConsentStatus.EXCLUDED):
            return GateDecision(False, None, f"consent is {src.consent.value}")
        if await self._is_blocked(src.id):
            return GateDecision(False, None, "source is blocked until a human clears it")
        if src.consent is ConsentStatus.APPROVED:
            return await self._reserve_full(src)
        return await self._reserve_probe(src)

    async def mark_blocked(self, source_id: str, reason: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO source_state (source_id, blocked_at, blocked_reason) "
                "VALUES (%s, %s, %s) ON CONFLICT (source_id) DO UPDATE "
                "SET blocked_at = EXCLUDED.blocked_at, blocked_reason = EXCLUDED.blocked_reason",
                (source_id, self._clock(), reason),
            )

    async def clear_block(self, source_id: str, *, by: str, reason: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE source_state SET blocked_at = NULL, cleared_by = %s, cleared_at = %s, "
                "clear_reason = %s WHERE source_id = %s",
                (by, self._clock(), reason, source_id),
            )

    async def _is_blocked(self, source_id: str) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT blocked_at FROM source_state WHERE source_id = %s", (source_id,)
            )
            row = await cur.fetchone()
        return bool(row and row[0] is not None)

    async def _reserve_full(self, src: SourceConfig) -> GateDecision:
        problem = self._decision_problem(src)
        if problem:
            return GateDecision(False, None, problem)
        if await self._reserve(_RESERVE_FETCH, src.id, src.daily_budget):
            return GateDecision(True, Mode.FULL, "approved")
        return GateDecision(False, None, "daily budget exhausted")

    async def _reserve_probe(self, src: SourceConfig) -> GateDecision:
        if src.probe_max > 0 and await self._reserve(_RESERVE_PROBE, src.id, src.probe_max):
            return GateDecision(True, Mode.PROBE, "pending consent: probe")
        return GateDecision(False, None, "probe limit reached for today")

    def _decision_problem(self, src: SourceConfig) -> str | None:
        if not src.decision_file:
            return "approved source has no decision file"
        root = self._root.resolve()
        path = (root / src.decision_file).resolve()
        if not path.is_relative_to(root):
            return "decision file path is outside the repository"
        if not path.exists():
            return f"decision file missing: {src.decision_file}"
        try:
            decision = load_decision(path)
        except ValueError as exc:
            return str(exc)
        return self._cross_check(src, decision)

    def _cross_check(self, src: SourceConfig, decision: Decision) -> str | None:
        today = self._clock().date()
        if decision.source != src.id:
            return f"decision file is for another source ({decision.source})"
        if src.rate_seconds < decision.rate_seconds:
            return (
                f"rate_seconds {src.rate_seconds} is faster than the decision allows "
                f"({decision.rate_seconds})"
            )
        if src.contacts != decision.contacts:
            return "contacts policy does not match the decision file"
        if decision.approved_on > today:
            return f"decision file is approved in the future ({decision.approved_on})"
        if decision.expires < today:
            return f"decision file expired on {decision.expires}"
        return None

    async def _reserve(self, sql: str, source_id: str, limit: int) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute(sql, (source_id, self._clock().date(), limit))
            return await cur.fetchone() is not None
