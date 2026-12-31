"""Job definitions as data: what to run, how to tell whether work remains, how to tell it is progressing."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from atlas_engine.supervisor.policy import RestartPolicy

DAY_SECONDS = 86400
Window = tuple[
    float, float
]  # (start, end) in seconds after 00:00 UTC; end < start wraps past midnight
AFTER_MIDNIGHT = (
    60  # run again a minute after the UTC day starts, so a fresh daily budget is certain
)


@dataclass(frozen=True)
class JobSpec:
    name: str
    argv: tuple[str, ...]
    remaining_sql: str  # one integer: units of work left; 0 means the job is finished
    progress_sql: str  # one integer that only grows while the job works
    stall_seconds: float = 900.0
    policy: RestartPolicy = field(default_factory=RestartPolicy)
    human_gate_codes: frozenset[int] = frozenset({5})
    stop_sql: str = (
        ""  # optional: text of why the last run stopped, for commands that do not print it
    )
    env: tuple[tuple[str, str], ...] = ()
    interval_seconds: float = 0.0  # polling job: run again this long after each clean run (0 = off)
    window: Window | None = None  # only run inside this UTC time window (off-peak politeness)
    daily: bool = False  # run once per UTC day (publishers, refreshes) instead of continuously


def parse_window(text: str) -> Window | None:
    """'15:30-00:30' to seconds of the UTC day; empty means no window."""
    if not text:
        return None
    start, end = (part.strip() for part in text.split("-"))

    def seconds(clock: str) -> float:
        hours, minutes = clock.split(":")
        return int(hours) * 3600 + int(minutes) * 60

    return seconds(start), seconds(end)


def in_window(now: float, window: Window | None) -> bool:
    if window is None:
        return True
    second = now % DAY_SECONDS
    start, end = window
    return start <= second < end if start < end else (second >= start or second < end)


def seconds_until_window_start(now: float, window: Window | None) -> float:
    if window is None or in_window(now, window):
        return 0.0
    return (window[0] - now % DAY_SECONDS) % DAY_SECONDS


def seconds_until_window_end(now: float, window: Window | None) -> float:
    if window is None:
        return float("inf")
    return (window[1] - now % DAY_SECONDS) % DAY_SECONDS


def seconds_until_next_utc_day(now: float) -> float:
    return DAY_SECONDS - now % DAY_SECONDS + AFTER_MIDNIGHT


def load_jobs(path: Path) -> list[JobSpec]:
    specs = []
    for entry in yaml.safe_load(Path(path).read_text())["jobs"]:
        policy = RestartPolicy(**entry.get("policy", {}))
        specs.append(
            JobSpec(
                name=entry["name"],
                argv=tuple(os.path.expanduser(str(a)) for a in entry["argv"]),
                remaining_sql=entry["remaining_sql"],
                progress_sql=entry["progress_sql"],
                stall_seconds=float(entry.get("stall_seconds", 900)),
                policy=policy,
                human_gate_codes=frozenset(entry.get("human_gate_codes", [5])),
                stop_sql=entry.get("stop_sql", ""),
                env=tuple((k, str(v)) for k, v in entry.get("env", {}).items()),
                daily=bool(entry.get("daily", False)),
                window=parse_window(str(entry.get("window_utc", ""))),
                interval_seconds=float(entry.get("interval_seconds", 0)),
            )
        )
    return specs
