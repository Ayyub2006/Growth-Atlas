import os

from atlas_engine.supervisor.health import acquire_lock, evaluate, launchd_plist

NOW = 1_000_000.0


def status(jobs, updated=NOW - 10):
    return {"updated_at": updated, "jobs": jobs}


def test_a_healthy_snapshot_has_no_problems():
    report = evaluate(
        status({"a": {"state": "running"}, "b": {"state": "waiting"}, "c": {"state": "finished"}}),
        now=NOW,
    )
    assert report.ok and report.problems == []


def test_a_stale_heartbeat_means_the_supervisor_is_down():
    report = evaluate(status({"a": {"state": "running"}}, updated=NOW - 600), now=NOW, max_age=180)
    assert not report.ok and any("supervisor" in p and "down" in p for p in report.problems)


def test_blocked_and_circuit_open_jobs_are_reported_by_name():
    report = evaluate(
        status(
            {"a": {"state": "blocked", "last_reason": "challenge"}, "b": {"state": "circuit_open"}}
        ),
        now=NOW,
    )
    assert (
        not report.ok
        and any(p.startswith("a:") for p in report.problems)
        and any(p.startswith("b:") for p in report.problems)
    )


def test_a_missing_status_file_is_a_problem_not_a_crash():
    assert not evaluate(None, now=NOW).ok


def test_only_one_supervisor_can_hold_the_lock_and_a_dead_pid_does_not_block(tmp_path):
    lock = tmp_path / "supervisor.lock"
    assert acquire_lock(lock, pid=os.getpid()) is True
    assert acquire_lock(lock, pid=os.getpid() + 1) is False  # the holder (this process) is alive
    lock.write_text("999999999")  # no such process
    assert acquire_lock(lock, pid=os.getpid()) is True


def test_the_launchd_definition_runs_the_supervisor_with_keepalive_from_the_engine_directory():
    plist = launchd_plist("/Users/x/engine", "/Users/x/engine/.venv/bin/python")
    assert (
        "<key>KeepAlive</key>" in plist
        and "<true/>" in plist
        and "atlas_engine.cli" in plist
        and "supervise" in plist
    )
    assert (
        "<key>WorkingDirectory</key>" in plist
        and "/Users/x/engine" in plist
        and "RunAtLoad" in plist
    )


def test_the_launchd_definition_is_valid_xml_plist_with_the_shell_command_intact():
    import plistlib

    data = plistlib.loads(
        launchd_plist("/Users/x/engine", "/Users/x/engine/.venv/bin/python").encode()
    )
    command = data["ProgramArguments"][2]
    assert "&&" in command and command.endswith("atlas_engine.cli supervise")
    assert data["KeepAlive"] is True and data["RunAtLoad"] is True


def test_paths_with_special_characters_stay_valid():
    import plistlib

    data = plistlib.loads(
        launchd_plist(
            "/Users/Nash Nazar/a&b/engine", "/Users/Nash Nazar/a&b/.venv/bin/python"
        ).encode()
    )
    assert "a&b" in data["ProgramArguments"][2]
