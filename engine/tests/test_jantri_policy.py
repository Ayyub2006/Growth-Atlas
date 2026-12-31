from datetime import date, timedelta

import pytest

from atlas_engine.jantri_policy import DEMOTED_CAP, STAGE1_CAP, STAGE2_CAP, DayStat, daily_cap

TODAY = date(2026, 12, 10)


def clean_days(n, start_back=1):
    return [
        DayStat(TODAY - timedelta(days=start_back + i), requests=5000, errors=0, escalations=0)
        for i in range(n)
    ]


def test_a_new_collector_starts_at_stage_one():
    assert daily_cap([], TODAY) == STAGE1_CAP == 10000


def test_seven_consecutive_clean_days_promote_to_stage_two():
    assert daily_cap(clean_days(7), TODAY) == STAGE2_CAP == 10000


def test_six_clean_days_are_not_enough():
    assert daily_cap(clean_days(6), TODAY) == STAGE1_CAP


def test_a_gap_in_the_run_history_blocks_promotion():
    days = clean_days(7)
    del days[3]  # a day with no run at all
    assert daily_cap(days, TODAY) == STAGE1_CAP


@pytest.mark.parametrize(
    "trouble", [{"errors": 1}, {"escalations": 1}, {"degraded": True}, {"challenge": True}]
)
def test_any_trouble_in_the_last_seven_days_blocks_promotion(trouble):
    days = clean_days(7)
    days[5] = DayStat(days[5].day, requests=5000, **{"errors": 0, "escalations": 0, **trouble})
    assert daily_cap(days, TODAY) == STAGE1_CAP


@pytest.mark.parametrize("trouble", [{"degraded": True}, {"challenge": True}, {"escalations": 3}])
def test_serious_trouble_in_the_last_48_hours_demotes_the_cap(trouble):
    days = clean_days(7)
    days[1] = DayStat(days[1].day, requests=5000, **{"errors": 0, "escalations": 0, **trouble})
    assert daily_cap(days, TODAY) == DEMOTED_CAP == 3000


def test_trouble_today_also_demotes_immediately():
    today_bad = [
        DayStat(TODAY, requests=800, errors=4, escalations=3, degraded=True),
        *clean_days(7),
    ]
    assert daily_cap(today_bad, TODAY) == DEMOTED_CAP


def test_old_trouble_beyond_48_hours_demotes_nothing_but_still_blocks_stage_two():
    days = clean_days(10)
    days[4] = DayStat(
        days[4].day, requests=5000, errors=0, escalations=0, degraded=True
    )  # 5 days ago
    assert daily_cap(days, TODAY) == STAGE1_CAP


@pytest.mark.asyncio
async def test_day_stats_accumulate_across_runs_and_load_back(db):
    from atlas_engine.jantri_policy import load_history, record_day

    await record_day(
        db, TODAY, requests=100, errors=1, escalations=0, degraded=False, challenge=False
    )
    await record_day(
        db, TODAY, requests=50, errors=0, escalations=3, degraded=True, challenge=False
    )
    [stat] = await load_history(db, TODAY)
    assert (stat.requests, stat.errors, stat.escalations, stat.degraded, stat.challenge) == (
        150,
        1,
        3,
        True,
        False,
    )
