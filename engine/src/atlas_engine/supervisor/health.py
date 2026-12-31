"""Health evaluation of the supervisor's status snapshot, the single-instance lock, and the launchd definition."""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

BAD_STATES = {"blocked", "circuit_open"}


@dataclass
class HealthReport:
    ok: bool
    problems: list[str] = field(default_factory=list)


def evaluate(status: dict | None, *, now: float, max_age: float = 180.0) -> HealthReport:
    if not status:
        return HealthReport(False, ["supervisor: no status file (never started, or down)"])
    problems = []
    age = now - float(status.get("updated_at", 0))
    if age > max_age:
        problems.append(f"supervisor: heartbeat is {int(age)} s old, so it is down")
    for name, job in sorted(status.get("jobs", {}).items()):
        if job.get("state") in BAD_STATES:
            problems.append(
                f"{name}: {job['state']} ({job.get('last_reason') or 'see alerts.jsonl'})"
            )
    return HealthReport(not problems, problems)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def acquire_lock(path: Path, *, pid: int) -> bool:
    """One supervisor at a time. A lock left by a dead process is taken over."""
    path = Path(path)
    if path.exists():
        with contextlib.suppress(ValueError, OSError):
            holder = int(path.read_text().strip())
            if holder != pid and _alive(holder):
                return False
    path.write_text(str(pid))
    return True


def launchd_plist(
    engine_dir: str, python: str, label: str = "com.automationsbyelite.atlas-supervisor"
) -> str:
    """Runs the supervisor from the engine directory, loading .env at start so no secret is ever written into the plist."""
    command = escape(
        f"cd '{engine_dir}' && set -a && . ./.env && set +a && exec '{python}' -m atlas_engine.cli supervise"
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{label}</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>-c</string><string>{command}</string></array>
  <key>WorkingDirectory</key><string>{escape(engine_dir)}</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>{escape(engine_dir)}/status/supervisor.out.log</string>
  <key>StandardErrorPath</key><string>{escape(engine_dir)}/status/supervisor.err.log</string>
</dict>
</plist>
"""
