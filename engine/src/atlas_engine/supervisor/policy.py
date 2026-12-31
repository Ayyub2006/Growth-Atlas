"""Pure restart policy for supervised jobs: every way a job can end maps to one tested decision.

finished        no work remains
wait_next_day   the job used its daily budget; run again after the next UTC midnight
human_gate      a challenge page or similar: never restarted automatically, a person decides
restart         crashed, killed, or exited with work left: retry after an exponential backoff
circuit_open    too many failures in the window (or a job that keeps exiting at once): stop trying for a cooldown and alert
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RestartPolicy:
    base_delay: float = 30.0
    max_delay: float = 900.0
    max_crashes: int = 5
    window: float = 3600.0
    early_exit_seconds: float = 60.0
    cooldown: float = 3600.0


@dataclass
class JobState:
    crashes: list[float] = field(default_factory=list)
    early_exits: list[float] = field(default_factory=list)
    circuit_open: bool = False


@dataclass(frozen=True)
class Decision:
    action: str
    delay: float = 0.0
    reason: str = ""


def _recent(times: list[float], now: float, window: float) -> list[float]:
    return [t for t in times if now - t <= window]


def _backoff(policy: RestartPolicy, count: int) -> float:
    return min(policy.max_delay, policy.base_delay * 2 ** (count - 1))


def _failure(
    state: JobState, times: list[float], policy: RestartPolicy, now: float, reason: str
) -> Decision:
    times.append(now)
    times[:] = _recent(times, now, policy.window)
    if len(times) >= policy.max_crashes:
        state.circuit_open = True
        return Decision(
            "circuit_open",
            policy.cooldown,
            f"{reason}: {len(times)} failures in {int(policy.window)}s",
        )
    return Decision("restart", _backoff(policy, len(times)), reason)


def decide(
    state: JobState,
    policy: RestartPolicy,
    *,
    exit_code: int,
    remaining: int,
    stop: str | None,
    ran_seconds: float,
    now: float,
    human_gate_codes: frozenset[int] = frozenset({5}),
    daily: bool = False,
    interval: float = 0.0,
) -> Decision:
    if remaining == 0:
        return Decision("finished", reason="no work remaining")
    if exit_code in human_gate_codes:
        return Decision("human_gate", reason=f"challenge or human gate (exit code {exit_code})")
    if exit_code != 0:
        return _failure(state, state.crashes, policy, now, f"crash (exit {exit_code})")
    if (
        interval > 0
    ):  # a polling job (for example an inbox): wait its interval after every clean run
        state.circuit_open = False
        state.crashes.clear()
        return Decision("wait", interval, "interval_done")
    if daily:  # a once-a-day job: a clean exit means today's run is done
        state.circuit_open = False
        state.crashes.clear()
        return Decision("wait_next_day", reason="daily_done")
    if stop == "window":  # the off-peak window closed: a normal stop, resume when it reopens
        return Decision("restart", 0.0, "window_closed")
    if stop in ("budget", "degraded"):
        state.circuit_open = False
        state.crashes.clear()
        state.early_exits.clear()
        return Decision("wait_next_day", reason=stop)
    if (
        ran_seconds < policy.early_exit_seconds
    ):  # exits at once with work left: broken, however politely it exits
        return _failure(state, state.early_exits, policy, now, "early_exit")
    state.circuit_open = False
    return Decision("restart", policy.base_delay, "exited_with_work_left")
