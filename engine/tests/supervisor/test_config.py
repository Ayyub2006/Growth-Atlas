from pathlib import Path

from atlas_engine.config import load_sources
from atlas_engine.supervisor.jobs import load_jobs

ROOT = Path(__file__).resolve().parents[2]


def test_the_shipped_jobs_load_and_are_well_formed():
    jobs = {j.name: j for j in load_jobs(ROOT / "config" / "supervisor" / "jobs.yaml")}
    assert {
        "gujrera_crawl",
        "jantri_rates",
        "gujrera_release",
        "jantri_release",
        "gujrera_project_refresh",
    } <= set(jobs)
    for job in jobs.values():
        assert (
            job.argv
            and job.remaining_sql.lower().startswith("select")
            and job.progress_sql.lower().startswith("select")
        )
        assert (
            job.stall_seconds == 0 or job.stall_seconds >= 60
        )  # 0 = no stall detection (polling jobs)


def test_the_crawl_budget_in_the_supervisor_matches_the_source_daily_budget():
    """The supervisor decides 'budget used, wait for tomorrow' from the same number the access gate enforces."""
    jobs = {j.name: j for j in load_jobs(ROOT / "config" / "supervisor" / "jobs.yaml")}
    budget = load_sources(ROOT / "config" / "sources")["gujrera"].daily_budget
    assert f">= {budget}" in jobs["gujrera_crawl"].stop_sql


def test_daily_publishers_are_daily_and_only_the_crawlers_are_continuous():
    jobs = {j.name: j for j in load_jobs(ROOT / "config" / "supervisor" / "jobs.yaml")}
    assert (
        jobs["gujrera_release"].daily
        and jobs["jantri_release"].daily
        and jobs["gujrera_project_refresh"].daily
    )
    assert not jobs["gujrera_crawl"].daily and not jobs["jantri_rates"].daily


def test_window_parsing_and_membership_including_windows_that_wrap_midnight():
    from atlas_engine.supervisor.jobs import (
        in_window,
        parse_window,
        seconds_until_window_end,
        seconds_until_window_start,
    )

    window = parse_window("15:30-00:30")  # 21:00 to 06:00 IST
    assert window == (15 * 3600 + 1800, 1800)
    hour = 3600
    assert (
        in_window(16 * hour, window)
        and in_window(23 * hour, window)
        and in_window(0.25 * hour, window)
    )
    assert not in_window(1 * hour, window) and not in_window(12 * hour, window)
    assert seconds_until_window_start(12 * hour, window) == 3.5 * hour
    assert seconds_until_window_end(23 * hour, window) == 1.5 * hour
    assert in_window(5, None) and seconds_until_window_start(5, None) == 0  # no window: always open
    assert parse_window("") is None


def test_the_jantri_job_runs_only_in_the_off_peak_window():
    jobs = {j.name: j for j in load_jobs(ROOT / "config" / "supervisor" / "jobs.yaml")}
    assert jobs["jantri_rates"].window == (17 * 3600 + 1800, 1800)
    assert jobs["gujrera_crawl"].window is None
