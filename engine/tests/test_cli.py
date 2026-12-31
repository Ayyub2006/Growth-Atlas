import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from atlas_engine.cli import app

runner = CliRunner()

SOURCE = """
id: {id}
tier: A
consent: {consent}
hosts: [127.0.0.1]
adapter: sitemap
seeds: ["http://127.0.0.1:9/sitemap.xml"]
{extra}
"""


@pytest.fixture
def world(tmp_path, sync_schema, database_url):
    sources = tmp_path / "sources"
    sources.mkdir()
    (tmp_path / "docs" / "access_decisions").mkdir(parents=True)
    (tmp_path / "docs" / "access_decisions" / "ok.md").write_text(
        "---\nsource: ok\napproved_on: 2026-11-01\nexpires: 2099-01-01\nrate_seconds: 3\n"
        "contacts: drop\napprover: Nash\nevidence: test\n---\n"
    )
    for sid, consent, extra in [
        ("pend", "pending_consent", ""),
        ("excl", "excluded", ""),
        ("ok", "approved", "decision_file: docs/access_decisions/ok.md"),
    ]:
        (sources / f"{sid}.yaml").write_text(SOURCE.format(id=sid, consent=consent, extra=extra))
    env = {
        "DATABASE_URL": database_url,
        "ATLAS_CONTACT_EMAIL": "test@example.com",
        "ATLAS_DB_SCHEMA": sync_schema,
        "ATLAS_SOURCES_DIR": str(sources),
        "ATLAS_ROOT": str(tmp_path),
        "ATLAS_SNAPSHOT_DIR": str(tmp_path / "snapshots"),
    }
    assert runner.invoke(app, ["migrate"], env=env).exit_code == 0
    return env


def invoke(world, *args, **extra_env):
    return runner.invoke(app, list(args), env={**world, **extra_env})


def test_migrate_is_idempotent(world):
    result = invoke(world, "migrate")
    assert result.exit_code == 0 and "nothing" in result.output


def test_full_run_on_a_pending_source_is_refused_with_a_clear_reason(world):
    result = invoke(world, "run", "pend")
    assert result.exit_code == 2 and "probe" in result.output


def test_probe_on_an_excluded_source_is_refused(world):
    result = invoke(world, "probe", "excl")
    assert result.exit_code == 2 and "excluded" in result.output


def test_unknown_source_is_a_clean_error(world):
    result = invoke(world, "probe", "nope")
    assert result.exit_code == 2 and "unknown source" in result.output


def test_probe_on_a_pending_source_runs_and_reports(world):
    result = invoke(world, "probe", "pend", "--max", "1")
    assert result.exit_code == 0, result.output
    report = json.loads(result.output.strip().splitlines()[-1])
    assert report["source_id"] == "pend" and report["mode"] == "probe" and report["requests"] == 1


def test_status_lists_every_source_with_consent_and_disk(world):
    result = invoke(world, "status")
    assert result.exit_code == 0
    for word in ("pend", "pending_consent", "excl", "excluded", "approved", "free disk"):
        assert word in result.output


def test_runs_refuse_to_start_when_disk_is_low(world):
    result = invoke(world, "run", "ok", ATLAS_MIN_FREE_GB="999999")
    assert result.exit_code == 3 and "disk" in result.output


def test_blocked_source_can_be_cleared_by_a_human(world):
    import asyncio

    from atlas_engine.db import create_pool
    from atlas_engine.gate import AccessGate

    async def block():
        pool = await create_pool(world["DATABASE_URL"], schema=world["ATLAS_DB_SCHEMA"])
        await AccessGate(pool, root=Path(world["ATLAS_ROOT"])).mark_blocked("pend", "challenge")
        await pool.close()

    asyncio.run(block())
    assert "blocked=YES" in invoke(world, "status").output
    result = invoke(
        world, "source", "clear", "pend", "--reason", "permission granted", "--by", "nash"
    )
    assert result.exit_code == 0
    after = invoke(world, "status", "--source", "pend").output
    assert "blocked=no" in after and "blocked=YES" not in after


def test_robots_check_refuses_excluded_sources(world):
    result = invoke(world, "robots-check", "excl")
    assert result.exit_code == 2


def test_export_writes_a_verified_bundle_for_approved_sources_only(world, tmp_path):
    out = tmp_path / "out"
    result = invoke(world, "export", "--out", str(out))
    assert result.exit_code == 0, result.output
    report = json.loads(result.output.strip().splitlines()[-1])
    assert report["problems"] == [] and report["name"].startswith("bundle-")
    manifest = json.loads((out / report["name"] / "manifest.json").read_text())
    assert manifest["sources"] == ["ok"]


def test_export_with_a_bad_since_value_is_a_clean_error(world, tmp_path):
    result = invoke(world, "export", "--out", str(tmp_path / "o"), "--since", "yesterday-ish")
    assert result.exit_code == 2 and "since" in result.output


def test_probe_on_an_approved_source_points_to_run_instead(world):
    result = invoke(world, "probe", "ok")
    assert result.exit_code == 2 and "run" in result.output and "approved" in result.output


def test_reparse_with_a_bad_since_value_is_a_clean_error(world):
    result = invoke(world, "reparse", "ok", "--since", "last tuesday")
    assert result.exit_code == 2 and "since" in result.output


def test_prune_command_reports_deleted_rows(world):
    result = invoke(world, "prune", "--days", "90")
    assert result.exit_code == 0 and "deleted" in result.output


def test_quarantine_list_is_empty_on_a_fresh_database(world):
    result = invoke(world, "quarantine", "list")
    assert result.exit_code == 0 and "no open quarantine" in result.output


def test_quarantine_replay_and_project_run_cleanly_on_an_approved_source(world):
    assert invoke(world, "quarantine", "replay", "ok").exit_code == 0
    projected = invoke(world, "project", "ok")
    assert projected.exit_code == 0 and "projected" in projected.output


def test_status_shows_quarantine_and_drift_counts(world):
    out = invoke(world, "status", "--source", "ok").output
    assert "quarantine=0" in out and "drift=" in out
