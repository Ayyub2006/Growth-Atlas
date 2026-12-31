"""The supervisor: runs every job under the restart policy, watches progress, writes status, never dies quietly."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import time
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path

from atlas_engine.supervisor.alerts import Alerter
from atlas_engine.supervisor.jobs import (
    JobSpec,
    in_window,
    seconds_until_next_utc_day,
    seconds_until_window_end,
    seconds_until_window_start,
)
from atlas_engine.supervisor.policy import JobState, decide
from atlas_engine.supervisor.stall import StallDetector

Probe = Callable[[JobSpec], Awaitable[tuple[int, int]]]
StopProbe = Callable[[JobSpec], Awaitable[str | None]]
KILL_GRACE = 5.0
BLOCK_POLL = 1.0


def _stop_reason(lines: deque[str]) -> str | None:
    """Why a command says it stopped: the last JSON line it printed, with budget stops normalised."""
    for line in reversed(lines):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return _normalise(data.get("stopped") or data.get("stopped_reason"))
    return None


def _normalise(reason: object) -> str | None:
    if not reason:
        return None
    text = str(reason)
    return "budget" if "budget" in text.lower() else text


def _open_log(path: Path):
    return open(path, "ab")


class Supervisor:
    def __init__(
        self,
        specs: list[JobSpec],
        *,
        probe: Probe,
        alerter: Alerter,
        log_dir: Path,
        stop_probe: StopProbe | None = None,
        health_interval: float = 60.0,
        next_day_wait: Callable[[float], float] = seconds_until_next_utc_day,
        clock: Callable[[], float] = time.time,
        cwd: Path | None = None,
    ):
        self._specs = specs
        self._probe = probe
        self._stop_probe = stop_probe
        self._alerter = alerter
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._health = health_interval
        self._next_day_wait = next_day_wait
        self._clock = clock
        self._cwd = cwd
        self._stopping = asyncio.Event()
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self.jobs: dict[str, dict] = {
            s.name: {
                "state": "starting",
                "restarts": 0,
                "last_exit": None,
                "last_stop": None,
                "progress": None,
            }
            for s in specs
        }

    def stop(self) -> None:
        self._stopping.set()

    async def _sleep(self, seconds: float) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._stopping.wait(), timeout=seconds)

    def _snapshot(self) -> None:
        self._alerter.write_status(
            {"supervisor_pid": os.getpid(), "jobs": self.jobs}, now=self._clock()
        )

    def _alert(self, spec: JobSpec, kind: str, level: str, text: str) -> None:
        self._alerter.alert(f"{spec.name}:{kind}", level, text, now=self._clock())

    async def run(self) -> None:
        beat = asyncio.create_task(self._heartbeat())
        try:
            await asyncio.gather(*(self._job(spec) for spec in self._specs))
        finally:
            beat.cancel()
            self._snapshot()

    async def _heartbeat(self) -> None:
        while not self._stopping.is_set():
            self._snapshot()
            await self._sleep(self._health)

    async def _terminate(self, proc: asyncio.subprocess.Process) -> None:
        if proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.send_signal(signal.SIGTERM)
        try:
            await asyncio.wait_for(proc.wait(), KILL_GRACE)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()

    async def _read(self, stream: asyncio.StreamReader | None, lines: deque[str]) -> None:
        while stream is not None and (line := await stream.readline()):
            lines.append(line.decode(errors="replace").strip())

    async def _job(self, spec: JobSpec) -> None:
        info, state, detector = self.jobs[spec.name], JobState(), StallDetector(spec.stall_seconds)
        while not self._stopping.is_set():
            remaining, progress = await self._probe(spec)
            if remaining != 0 and not in_window(self._clock(), spec.window):
                info["state"] = (
                    "waiting_window"  # off-peak politeness: this job only runs inside its window
                )
                self._snapshot()
                await self._sleep(max(1.0, seconds_until_window_start(self._clock(), spec.window)))
                continue
            if remaining == 0:
                info["state"] = "finished"
                self._snapshot()
                return
            lines: deque[str] = deque(maxlen=30)
            with _open_log(self._log_dir / f"{spec.name}.log") as log:
                proc = await asyncio.create_subprocess_exec(
                    *spec.argv,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=log,
                    env={**os.environ, **dict(spec.env)},
                )
                self._procs[spec.name] = proc
                info.update(state="running", pid=proc.pid, progress=progress)
                started, stalled, window_closed = self._clock(), False, False
                detector.reset()
                reader = asyncio.create_task(self._read(proc.stdout, lines))
                while True:
                    waiter = asyncio.ensure_future(proc.wait())
                    stopper = asyncio.ensure_future(self._stopping.wait())
                    done, _ = await asyncio.wait(
                        {waiter, stopper},
                        timeout=min(
                            self._health, seconds_until_window_end(self._clock(), spec.window)
                        ),
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    stopper.cancel()
                    if waiter in done:
                        break
                    waiter.cancel()
                    if (
                        self._stopping.is_set()
                    ):  # stop requested: end the child now, do not wait for the next tick
                        await self._terminate(proc)
                        break
                    if not in_window(
                        self._clock(), spec.window
                    ):  # the window closed: end the run gracefully
                        window_closed = True
                        await self._terminate(proc)
                        break
                    _, progress = await self._probe(spec)
                    info["progress"] = progress
                    if self._stopping.is_set():
                        await self._terminate(proc)
                        break
                    if spec.stall_seconds > 0 and detector.observe(progress, now=self._clock()):
                        stalled = True
                        self._alert(
                            spec,
                            "stall",
                            "warn",
                            f"no progress for {int(spec.stall_seconds)} s; restarting",
                        )
                        await self._terminate(proc)
                        break
                await reader
            code = proc.returncode if proc.returncode is not None else -15
            if stalled and code == 0:
                code = -15
            if window_closed:
                code = 0
            if self._stopping.is_set():
                info["state"] = "stopped"
                return
            stop = "window" if window_closed else _stop_reason(lines)
            if (
                self._stop_probe is not None
            ):  # the database knows the budget; a job's own wording can be vague
                probed = _normalise(await self._stop_probe(spec))
                if probed == "budget" or stop is None:
                    stop = probed or stop
            remaining, _ = await self._probe(spec)
            decision = decide(
                state, spec.policy, exit_code=code, remaining=remaining, stop=stop,
                ran_seconds=self._clock() - started, now=self._clock(), human_gate_codes=spec.human_gate_codes,
                daily=spec.daily,
                interval=spec.interval_seconds,
            )  # fmt: skip
            info.update(
                last_exit=code,
                last_stop=stop,
                last_decision=decision.action,
                last_reason=decision.reason,
            )
            if await self._apply(spec, info, decision):
                return

    async def _apply(self, spec: JobSpec, info: dict, decision) -> bool:
        """Carry out a decision; True when the job is over (finished or stopped)."""
        action = decision.action
        if action == "finished":
            info["state"] = "finished"
            self._snapshot()
            return True
        if action == "human_gate":
            info["state"] = "blocked"
            self._alert(
                spec,
                "human_gate",
                "critical",
                f"{decision.reason}; needs a person (atlas health --clear {spec.name})",
            )
            marker = self._log_dir.parent / "blocked" / spec.name
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(decision.reason)
            while marker.exists() and not self._stopping.is_set():
                self._snapshot()
                await self._sleep(BLOCK_POLL)
            return self._stopping.is_set()
        if action == "circuit_open":
            info["state"] = "circuit_open"
            self._alert(
                spec,
                "circuit_open",
                "critical",
                f"{decision.reason}; pausing {int(decision.delay)} s",
            )
            delay = decision.delay
        elif action == "wait":
            info["state"] = "waiting"
            delay = decision.delay
        elif action == "wait_next_day":
            info["state"] = "waiting"
            delay = self._next_day_wait(self._clock())
            info["next_run_in_s"] = round(delay)
        else:  # restart
            info["state"] = "restarting"
            info["restarts"] += 1
            if decision.reason not in ("exited_with_work_left", "window_closed"):
                self._alert(
                    spec, "crash", "warn", f"{decision.reason}; restart in {decision.delay:.0f} s"
                )
            delay = decision.delay
        self._snapshot()
        await self._sleep(delay)
        return self._stopping.is_set()
