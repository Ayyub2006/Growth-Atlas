"""End-to-end: the real CLI in a subprocess against a hostile local site."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import pytest
from threaded_site import ThreadedSite

ENGINE_DIR = Path(__file__).resolve().parents[2]
RATE = 0.2


@pytest.fixture
def site():
    s = ThreadedSite(pages=12, page_delay=0.05)
    s.start()
    yield s
    s.stop()


@pytest.fixture
def world(tmp_path, sync_schema, database_url, site):
    (tmp_path / "docs" / "access_decisions").mkdir(parents=True)
    (tmp_path / "docs" / "access_decisions" / "e2e.md").write_text(
        "---\nsource: e2e\napproved_on: 2026-11-01\nexpires: 2099-01-01\nrate_seconds: 0.2\n"
        "contacts: drop\napprover: Nash\nevidence: test\n---\n"
    )
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "e2e.yaml").write_text(
        f"id: e2e\ntier: A\nconsent: approved\nhosts: [127.0.0.1]\nadapter: sitemap\n"
        f'seeds: ["http://127.0.0.1:{site.port}/sitemap.xml"]\nrate_seconds: {RATE}\n'
        "decision_file: docs/access_decisions/e2e.md\n"
    )
    (sources / "probe.yaml").write_text(
        f"id: probe\ntier: B\nconsent: pending_consent\nhosts: [127.0.0.1]\nadapter: sitemap\n"
        f'seeds: ["http://127.0.0.1:{site.port}/challenge", "http://127.0.0.1:{site.port}/p/1"]\n'
    )
    env = {
        **os.environ,
        "DATABASE_URL": database_url,
        "ATLAS_CONTACT_EMAIL": "test@example.com",
        "ATLAS_DB_SCHEMA": sync_schema,
        "ATLAS_SOURCES_DIR": str(sources),
        "ATLAS_ROOT": str(tmp_path),
        "ATLAS_SNAPSHOT_DIR": str(tmp_path / "snapshots"),
        "ATLAS_LEASE_SECONDS": "2",
    }
    cli = [sys.executable, "-m", "atlas_engine.cli"]
    subprocess.run([*cli, "migrate"], env=env, cwd=ENGINE_DIR, check=True, capture_output=True)
    return type("World", (), {"env": env, "cli": cli, "schema": sync_schema, "url": database_url})


def run(world, *args, timeout=60):
    return subprocess.run(
        [*world.cli, *args],
        check=False,
        env=world.env,
        cwd=ENGINE_DIR,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def scalar(world, sql):
    with psycopg.connect(world.url, options=f"-c search_path={world.schema}") as conn:
        return conn.execute(sql).fetchone()[0]


def last_json(result):
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_full_crawl_is_paced_complete_and_recorded(world, site):
    result = run(world, "run", "e2e")
    assert result.returncode == 0, result.stderr
    report = last_json(result)
    assert report["stopped_reason"] == "queue_empty" and report["counts"] == {"ok": 13}
    assert scalar(world, "SELECT count(*) FROM queue WHERE state = 'done'") == 13
    assert scalar(world, "SELECT count(*) FROM snapshot WHERE NOT evidence_only") == 13
    gaps = [b - a for a, b in zip(site.times("/p/")[:-1], site.times("/p/")[1:], strict=True)]
    assert min(gaps) >= RATE - 0.03, f"requests came faster than the limit: {min(gaps):.3f}s"


def test_kill_nine_midrun_then_resume_finishes_without_refetching_done_pages(world, site):
    proc = subprocess.Popen(
        [*world.cli, "run", "e2e"],
        env=world.env,
        cwd=ENGINE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.monotonic() + 30
    while len(site.times("/p/")) < 4 and time.monotonic() < deadline:
        time.sleep(0.05)
    proc.send_signal(signal.SIGKILL)
    proc.wait(10)
    time.sleep(2.5)  # lease expiry for the page that was in flight
    result = run(world, "run", "e2e")
    assert result.returncode == 0, result.stderr
    assert scalar(world, "SELECT count(*) FROM queue WHERE state = 'done'") == 13
    hit_counts = [site.count(f"/p/{i}") for i in range(12)]
    assert max(hit_counts) <= 2 and sum(1 for c in hit_counts if c == 2) <= 1
    assert min(hit_counts) >= 1


def test_sigterm_stops_gracefully_and_leaves_nothing_leased(world, site):
    proc = subprocess.Popen(
        [*world.cli, "run", "e2e"],
        env=world.env,
        cwd=ENGINE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 30
    while len(site.times("/p/")) < 3 and time.monotonic() < deadline:
        time.sleep(0.05)
    proc.send_signal(signal.SIGTERM)
    out, _err = proc.communicate(timeout=20)
    assert proc.returncode == 0
    assert json.loads(out.strip().splitlines()[-1])["stopped_reason"] == "stopped"
    assert scalar(world, "SELECT count(*) FROM queue WHERE state = 'leased'") == 0
    assert scalar(world, "SELECT count(*) FROM queue WHERE state = 'pending'") > 0


def test_a_challenge_page_blocks_the_source_until_a_human_clears_it(world, site):
    first = run(world, "probe", "probe")
    assert first.returncode == 0, first.stderr
    assert last_json(first)["stopped_reason"] == "blocked"
    assert site.count("/p/1") == 0
    before = site.count("/challenge")
    again = run(world, "probe", "probe")
    assert last_json(again)["requests"] == 0 or last_json(again)["stopped_reason"] == "gate_denied"
    assert site.count("/challenge") == before
    assert "blocked=YES" in run(world, "status").stdout
    cleared = run(
        world, "source", "clear", "probe", "--reason", "permission granted", "--by", "nash"
    )
    assert cleared.returncode == 0
    assert "blocked=no" in run(world, "status", "--source", "probe").stdout
