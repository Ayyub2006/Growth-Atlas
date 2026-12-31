"""Detect a running job that has stopped making progress (a flat progress counter), e.g. after the Mac slept or a source hung."""

from __future__ import annotations


class StallDetector:
    def __init__(self, window: float):
        self._window = window
        self._last: int | None = None
        self._changed_at = 0.0

    def reset(self) -> None:
        self._last = None

    def observe(self, progress: int, *, now: float) -> bool:
        """True when the counter has not changed for longer than the window. Any change, even backwards, is a new baseline."""
        if self._last is None or progress != self._last:
            self._last, self._changed_at = progress, now
            return False
        return now - self._changed_at > self._window
