"""Adaptive request pacing: slow down when the server errors or gets slow, recover gradually when it is healthy.

The base delay is the politeness floor and is never undercut; the ceiling bounds the slowdown. Errors and throttling
statuses (429, 5xx) double the delay; a latency spike against the recent median slows it by half again; every
`recover_after` consecutive healthy requests shave a fifth off the extra delay.
"""

from __future__ import annotations

import math
import statistics
from collections import deque

THROTTLE_STATUSES = frozenset({429, 500, 502, 503, 504})
SPIKE_FACTOR = 2.0
SPIKE_RUN = 3
MIN_SPIKE_LATENCY = 0.5  # seconds; faster responses are never a sign of a struggling server
SNAP_BELOW = 0.25  # seconds of extra delay below which the pacer returns exactly to the base


class AdaptivePacer:
    def __init__(self, base: float, ceiling: float, *, recover_after: int = 20, window: int = 50):
        self._base, self._ceiling, self._recover_after = base, ceiling, recover_after
        self._delay = base
        self._healthy_run = 0
        self._latencies: deque[float] = deque(maxlen=window)
        self._spikes = 0
        self.escalations = 0

    def delay(self) -> float:
        return self._delay

    def _clamp(self, value: float) -> None:
        self._delay = min(self._ceiling, max(self._base, value))

    def observe_status(
        self, status: int, *, latency: float, retry_after: float | None = None
    ) -> None:
        self.observe(latency=latency, ok=status not in THROTTLE_STATUSES)
        if retry_after and status in THROTTLE_STATUSES and math.isfinite(retry_after):
            self._clamp(max(self._delay, retry_after))

    def observe(self, *, latency: float, ok: bool) -> None:
        if not ok:
            self._healthy_run, self._spikes = 0, 0
            self.escalations += 1
            self._clamp(self._delay * 2)
            return
        if not math.isfinite(latency) or latency <= 0:
            latency = 0.0
        baseline = statistics.median(self._latencies) if len(self._latencies) >= 10 else None
        if baseline and latency > max(SPIKE_FACTOR * baseline, MIN_SPIKE_LATENCY):
            self._spikes += 1
            self._healthy_run = 0
            if self._spikes >= SPIKE_RUN:
                self.escalations += 1
                self._spikes = 0
                self._clamp(self._delay * 1.5)
            return  # a spike is not added to the baseline
        self._spikes = 0
        self._latencies.append(latency)
        self._healthy_run += 1
        if self._healthy_run >= self._recover_after:
            self._healthy_run = 0
            extra = (self._delay - self._base) * 0.8
            self._clamp(self._base if extra < SNAP_BELOW else self._base + extra)
