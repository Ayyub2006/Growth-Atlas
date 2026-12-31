"""Per-host politeness: spacing, concurrency, jitter, adaptive backoff, Retry-After."""

from __future__ import annotations

import asyncio
import math
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

MAX_INTERVAL = 300.0
MAX_RETRY_AFTER = 3600.0
DECAY_EVERY = 5
DECAY_FACTOR = 0.9
BACKOFF_STATUSES = {429, 503}


@dataclass(frozen=True)
class Outcome:
    status: int | None
    retry_after: float | None
    elapsed: float

    @property
    def is_success(self) -> bool:
        return self.status is not None and (self.status < 400 or self.status == 404)


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    if not value or not value.strip():
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - now).total_seconds()
    if not math.isfinite(seconds):
        return None
    return min(max(seconds, 0.0), MAX_RETRY_AFTER)


@dataclass
class _HostState:
    base: float
    interval: float
    semaphore: asyncio.Semaphore
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    next_allowed: float = 0.0
    streak: int = 0


class Slot:
    def __init__(self, limiter: HostLimiter, host: str, started: float):
        self._limiter = limiter
        self._host = host
        self._started = started
        self._released = False

    def release(self, outcome: Outcome) -> None:
        if self._released:
            return
        self._released = True
        self._limiter._finish(self._host, self._started, outcome)


class HostLimiter:
    def __init__(
        self,
        *,
        min_interval: float,
        concurrency: int,
        jitter: float = 0.3,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
    ):
        self._min_interval = min_interval
        self._concurrency = concurrency
        self._jitter = jitter
        self._clock = clock
        self._sleeper = sleeper
        self._rng = rng or random.Random()
        self._hosts: dict[str, _HostState] = {}

    def _state(self, host: str) -> _HostState:
        if host not in self._hosts:
            self._hosts[host] = _HostState(
                base=self._min_interval,
                interval=self._min_interval,
                semaphore=asyncio.Semaphore(self._concurrency),
            )
        return self._hosts[host]

    def interval(self, host: str) -> float:
        return self._state(host).interval

    def raise_floor(self, host: str, seconds: float) -> None:
        state = self._state(host)
        state.base = max(state.base, seconds)
        state.interval = max(state.interval, seconds)

    async def acquire(self, host: str) -> Slot:
        state = self._state(host)
        await state.semaphore.acquire()
        try:
            async with state.lock:
                now = self._clock()
                start = max(now, state.next_allowed)
                # Jitter only ever adds delay, so a floor or Crawl-delay is never undercut.
                factor = 1 + self._rng.uniform(0, self._jitter)
                state.next_allowed = start + state.interval * factor
            if start > now:
                await self._sleeper(start - now)
        except BaseException:
            state.semaphore.release()
            raise
        return Slot(self, host, start)

    def _finish(self, host: str, started: float, outcome: Outcome) -> None:
        state = self._state(host)
        if outcome.status in BACKOFF_STATUSES:
            state.interval = min(state.interval * 2, MAX_INTERVAL)
            state.next_allowed = max(state.next_allowed, started + state.interval)
            state.streak = 0
        elif outcome.is_success:
            state.streak += 1
            if state.streak >= DECAY_EVERY:
                state.interval = max(state.base, state.interval * DECAY_FACTOR)
                state.streak = 0
        if outcome.retry_after:
            state.next_allowed = max(state.next_allowed, self._clock() + outcome.retry_after)
        state.semaphore.release()
