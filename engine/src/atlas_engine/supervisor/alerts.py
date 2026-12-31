"""Alerts and status snapshots. Every alert is a JSON line; warn and critical also notify, rate-limited per key.

A failing notifier must never take the supervisor down, and the status file is written atomically so a reader never
sees half a file. The heartbeat file is touched on every snapshot so "is the supervisor alive?" is one stat call.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

NOTIFY_LEVELS = {"warn", "critical"}


def macos_notify(title: str, text: str) -> None:
    script = f"display notification {json.dumps(text[:180])} with title {json.dumps(title[:80])}"
    subprocess.run(["osascript", "-e", script], check=False, timeout=10, capture_output=True)


class Alerter:
    def __init__(
        self,
        directory: Path,
        notify: Callable[[str, str], None] = macos_notify,
        min_interval: float = 3600.0,
        critical_sinks: Sequence[Callable[[str, str], None]] = (),
    ):
        self._dir = Path(directory)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._notify = notify
        self._critical_sinks = list(critical_sinks)
        self._min_interval = min_interval
        self._last_sent: dict[str, float] = {}

    def alert(self, key: str, level: str, text: str, *, now: float) -> bool:
        if now - self._last_sent.get(key, float("-inf")) < self._min_interval:
            return False
        self._last_sent[key] = now
        with open(self._dir / "alerts.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": now, "key": key, "level": level, "text": text}) + "\n")
        if level in NOTIFY_LEVELS:
            with contextlib.suppress(Exception):  # alerting must never stop the supervisor
                self._notify(f"Atlas engine: {key}", text)
        if level == "critical":
            for sink in self._critical_sinks:
                with contextlib.suppress(Exception):
                    sink(f"Atlas engine: {key}", text)
        return True

    def write_status(self, data: dict, *, now: float) -> None:
        target = self._dir / "status.json"
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps({**data, "updated_at": now}, indent=1, default=str))
        os.replace(temp, target)
        (self._dir / "heartbeat").write_text(str(now))
