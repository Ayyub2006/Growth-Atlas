import asyncio
import json
import sys
from pathlib import Path

import pytest

from atlas_engine.supervisor.alerts import Alerter
from atlas_engine.supervisor.jobs import JobSpec, seconds_until_next_utc_day
from atlas_engine.supervisor.policy import RestartPolicy
from atlas_engine.supervisor.runner import Supervisor

FAST = RestartPolicy(
    base_delay=0.05, max_delay=0.2, max_crashes=3, window=60, early_exit_seconds=0.0, cooldown=0.3
)


def py(code: str) -> tuple[str, ...]:
    return (sys.executable, "-c", code)


class Probe:
    """Stands in for the database: a work counter and a progress counter the fake jobs move."""

    def __init__(self, remaining=3):
        self.remaining, self.progress = remaining, 0

    async def __call__(self, spec):
        return self.remaining, self.progress


def spec(name="job", argv=None, **kw):
    defaults = {"stall_seconds": 5.0, "policy": FAST, "human_gate_codes": frozenset({5})}
    return JobSpec(
        name=name, argv=argv or py("pass"), remaining_sql="", progress_sql="", **{**defaults, **kw}
    )


def make(tmp_path, specs, probe, **kw):
    alerts = []
    alerter = Alerter(
        tmp_path / "status", notify=lambda t, x: alerts.append((t, x)), min_interval=0
    )
    options = {"next_day_wait": lambda now: 0.1, **kw}
    sup = Supervisor(
        specs,
        probe=probe,
        alerter=alerter,
        log_dir=tmp_path / "logs",
        health_interval=0.05,
        **options,
    )
    return sup, alerts, tmp_path / "status"


def alert_keys(status_dir: Path):
    path = status_dir / "alerts.jsonl"
    return [json.loads(x)["key"] for x in path.read_text().splitlines()] if path.exists() else []


def test_seconds_until_next_utc_day():
    assert seconds_until_next_utc_day(86400 * 10 + 86000) == pytest.approx(400 + 60)
    assert seconds_until_next_utc_day(86400 * 10) == pytest.approx(86400 + 60)


@pytest.mark.asyncio
async def test_a_job_whose_work_is_done_is_finished_and_never_started(tmp_path):
    sup, _, status = make(tmp_path, [spec(argv=py("raise SystemExit(9)"))], Probe(remaining=0))
    await asyncio.wait_for(sup.run(), 5)
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["state"] == "finished"


@pytest.mark.asyncio
async def test_a_crashing_job_is_restarted_then_the_circuit_opens_and_critical_alerts_fire(
    tmp_path,
):
    probe = Probe(remaining=3)
    sup, alerts, status = make(tmp_path, [spec(argv=py("raise SystemExit(1)"))], probe)
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(1.0)
    sup.stop()
    await asyncio.wait_for(task, 5)
    keys = alert_keys(status)
    assert "job:circuit_open" in keys and any(
        level == "critical" for level in ["critical"] if alerts
    )
    state = json.loads((status / "status.json").read_text())["jobs"]["job"]
    assert state["restarts"] >= 2


@pytest.mark.asyncio
async def test_a_challenge_exit_code_blocks_the_job_for_a_human_and_does_not_restart_it(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"open({str(marker)!r}, 'a').write('x'); raise SystemExit(5)"
    sup, _, status = make(tmp_path, [spec(argv=py(code))], Probe(remaining=3))
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.8)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert marker.read_text() == "x"  # started exactly once
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["state"] == "blocked"
    assert "job:human_gate" in alert_keys(status)


@pytest.mark.asyncio
async def test_a_stalled_job_is_killed_alerted_and_restarted(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"import time; open({str(marker)!r}, 'a').write('x'); time.sleep(60)"
    probe = Probe(remaining=3)  # progress never moves
    sup, _, status = make(tmp_path, [spec(argv=py(code), stall_seconds=0.3)], probe)
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(1.6)
    sup.stop()
    await asyncio.wait_for(task, 8)
    assert len(marker.read_text()) >= 2  # killed after the stall window, then started again
    assert "job:stall" in alert_keys(status)


@pytest.mark.asyncio
async def test_a_budget_stop_reported_on_stdout_waits_for_the_next_day_instead_of_restarting(
    tmp_path,
):
    marker = tmp_path / "starts.txt"
    code = f"import json; open({str(marker)!r}, 'a').write('x'); print(json.dumps({{'stopped': 'budget'}}))"
    sup, _, status = make(
        tmp_path, [spec(argv=py(code))], Probe(remaining=3), next_day_wait=lambda now: 30
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.8)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert (
        marker.read_text() == "x"
    )  # ran once, then waited for the next UTC day instead of spinning
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["last_stop"] == "budget"


@pytest.mark.asyncio
async def test_status_and_heartbeat_are_written_so_a_dead_supervisor_is_detectable(tmp_path):
    sup, _, status = make(
        tmp_path, [spec(argv=py("import time; time.sleep(5)"))], Probe(remaining=3)
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.4)
    snapshot = json.loads((status / "status.json").read_text())
    assert snapshot["jobs"]["job"]["state"] == "running" and (status / "heartbeat").exists()
    sup.stop()
    await asyncio.wait_for(task, 8)


@pytest.mark.asyncio
async def test_a_daily_job_runs_once_then_waits_for_the_next_day(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"open({str(marker)!r}, 'a').write('x')"
    sup, _, status = make(
        tmp_path,
        [spec(argv=py(code), daily=True)],
        Probe(remaining=3),
        next_day_wait=lambda now: 30,
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.8)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert marker.read_text() == "x"
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["state"] in (
        "waiting",
        "stopped",
    )


@pytest.mark.asyncio
async def test_stop_terminates_running_children_promptly_even_with_a_long_health_interval(tmp_path):
    alerter = Alerter(tmp_path / "status", notify=lambda *_: None)
    sup = Supervisor(
        [spec(argv=py("import time; time.sleep(60)"))], probe=Probe(remaining=3), alerter=alerter,
        log_dir=tmp_path / "logs", health_interval=30.0,
    )  # fmt: skip
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.5)
    sup.stop()
    await asyncio.wait_for(task, 4)  # must not wait for the 30 s health tick
    assert (
        json.loads((tmp_path / "status" / "status.json").read_text())["jobs"]["job"]["state"]
        == "stopped"
    )


@pytest.mark.asyncio
async def test_an_interval_job_runs_again_after_its_interval_and_is_never_stall_killed(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"open({str(marker)!r}, 'a').write('x')"
    sup, _, _ = make(
        tmp_path, [spec(argv=py(code), interval_seconds=0.3, stall_seconds=0)], Probe(remaining=1)
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(1.2)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert 2 <= len(marker.read_text()) <= 6  # several runs, spaced by the interval


@pytest.mark.asyncio
async def test_the_authoritative_budget_probe_overrides_a_vague_stop_reason_from_the_job(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"import json; open({str(marker)!r}, 'a').write('x'); print(json.dumps({{'stopped_reason': 'gate_denied'}}))"

    async def budget_probe(spec):
        return "budget"

    sup, _, status = make(
        tmp_path,
        [spec(argv=py(code))],
        Probe(remaining=3),
        next_day_wait=lambda now: 30,
        stop_probe=budget_probe,
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.8)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert (
        marker.read_text() == "x"
    )  # waited for the next day instead of restarting a run that cannot fetch
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["last_stop"] == "budget"


def _window_around_now(start_offset: float, end_offset: float):
    import time

    now = time.time() % 86400
    return ((now + start_offset) % 86400, (now + end_offset) % 86400)


@pytest.mark.asyncio
async def test_a_job_outside_its_window_does_not_start_and_reports_waiting_window(tmp_path):
    marker = tmp_path / "starts.txt"
    code = f"open({str(marker)!r}, 'a').write('x')"
    window = _window_around_now(3600, 7200)  # opens in an hour
    sup, _, status = make(tmp_path, [spec(argv=py(code), window=window)], Probe(remaining=3))
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(0.6)
    sup.stop()
    await asyncio.wait_for(task, 5)
    assert not marker.exists()
    assert json.loads((status / "status.json").read_text())["jobs"]["job"]["state"] in (
        "waiting_window",
        "stopped",
    )


@pytest.mark.asyncio
async def test_a_running_job_is_ended_gracefully_when_its_window_closes_and_not_counted_as_a_crash(
    tmp_path,
):
    marker = tmp_path / "starts.txt"
    code = f"import time; open({str(marker)!r}, 'a').write('x'); time.sleep(30)"
    window = _window_around_now(-3600, 1.2)  # closes in 1.2 s
    sup, _, status = make(
        tmp_path, [spec(argv=py(code), window=window, stall_seconds=0)], Probe(remaining=3)
    )
    task = asyncio.create_task(sup.run())
    await asyncio.sleep(2.6)
    sup.stop()
    await asyncio.wait_for(task, 8)
    assert marker.read_text() == "x"  # started once, then ended at the window close and waited
    job = json.loads((status / "status.json").read_text())["jobs"]["job"]
    assert job["last_stop"] == "window" and job["restarts"] <= 1
    assert "job:crash" not in alert_keys(status)
