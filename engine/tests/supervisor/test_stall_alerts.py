import json

from atlas_engine.supervisor.alerts import Alerter
from atlas_engine.supervisor.stall import StallDetector


def test_progress_resets_the_clock_and_a_flat_counter_stalls_after_the_window():
    d = StallDetector(window=600)
    assert d.observe(10, now=0) is False
    assert d.observe(10, now=300) is False
    assert d.observe(11, now=590) is False  # progress: clock restarts
    assert d.observe(11, now=1100) is False  # 510 s without progress
    assert d.observe(11, now=1191) is True  # 601 s without progress


def test_reset_clears_the_history_for_a_restarted_job():
    d = StallDetector(window=100)
    d.observe(5, now=0)
    assert d.observe(5, now=200) is True
    d.reset()
    assert d.observe(5, now=300) is False


def test_a_counter_that_goes_backwards_counts_as_a_new_baseline_not_a_stall():
    d = StallDetector(window=100)
    d.observe(100, now=0)
    assert (
        d.observe(3, now=50) is False
        and d.observe(3, now=120) is False
        and d.observe(3, now=160) is True
    )


def test_alerts_are_written_as_json_lines_and_the_same_key_is_rate_limited(tmp_path):
    sent = []
    alerter = Alerter(
        tmp_path, notify=lambda title, text: sent.append((title, text)), min_interval=3600
    )
    assert alerter.alert("jantri:stall", "warn", "no progress for 15 min", now=1000) is True
    assert (
        alerter.alert("jantri:stall", "warn", "no progress for 20 min", now=1500) is False
    )  # same key within an hour
    assert alerter.alert("jantri:stall", "warn", "no progress for 90 min", now=5000) is True
    lines = [json.loads(x) for x in (tmp_path / "alerts.jsonl").read_text().splitlines()]
    assert len(lines) == 2 and lines[0]["key"] == "jantri:stall" and lines[0]["level"] == "warn"
    assert len(sent) == 2


def test_info_alerts_are_logged_but_do_not_notify_and_a_failing_notifier_never_raises(tmp_path):
    def boom(title, text):
        raise RuntimeError("no display")

    alerter = Alerter(tmp_path, notify=boom, min_interval=0)
    assert alerter.alert("x", "info", "fine", now=1) is True
    assert alerter.alert("y", "critical", "down", now=2) is True  # notifier error is swallowed
    assert len((tmp_path / "alerts.jsonl").read_text().splitlines()) == 2


def test_status_snapshot_is_written_atomically_and_readable(tmp_path):
    alerter = Alerter(tmp_path, notify=lambda *_: None)
    alerter.write_status({"jobs": {"a": {"state": "running"}}}, now=42)
    data = json.loads((tmp_path / "status.json").read_text())
    assert data["jobs"]["a"]["state"] == "running" and data["updated_at"] == 42
    assert (tmp_path / "heartbeat").exists()


def test_critical_sinks_get_critical_alerts_only(tmp_path):
    seen = []
    alerter = Alerter(
        tmp_path,
        notify=lambda *_: None,
        min_interval=0,
        critical_sinks=[lambda t, x: seen.append(t)],
    )
    alerter.alert("a", "warn", "w", now=1)
    alerter.alert("b", "info", "i", now=2)
    alerter.alert("c", "critical", "c", now=3)
    assert seen == ["Atlas engine: c"]


def test_a_failing_critical_sink_never_raises(tmp_path):
    def boom(title, text):
        raise OSError("smtp down")

    alerter = Alerter(tmp_path, notify=lambda *_: None, min_interval=0, critical_sinks=[boom])
    assert alerter.alert("c", "critical", "c", now=1) is True
