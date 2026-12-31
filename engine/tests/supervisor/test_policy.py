import pytest

from atlas_engine.supervisor.policy import JobState, RestartPolicy, decide

P = RestartPolicy(
    base_delay=30, max_delay=300, max_crashes=3, window=3600, early_exit_seconds=60, cooldown=1800
)
T0 = 1_000_000.0


def run(state=None, *, code=0, remaining=5, stop=None, ran=600, now=T0, gate_codes=frozenset({5})):
    state = state or JobState()
    return decide(
        state,
        P,
        exit_code=code,
        remaining=remaining,
        stop=stop,
        ran_seconds=ran,
        now=now,
        human_gate_codes=gate_codes,
    )


def test_finished_when_no_work_remains_regardless_of_exit_code_zero():
    assert run(remaining=0).action == "finished"


def test_exit_with_work_left_and_budget_stop_waits_for_the_next_utc_day():
    d = run(stop="budget")
    assert d.action == "wait_next_day" and d.reason == "budget"


def test_challenge_exit_code_is_a_human_gate_never_auto_restarted():
    d = run(code=5)
    assert d.action == "human_gate" and "challenge" in d.reason


def test_a_crash_restarts_with_exponential_backoff_capped():
    state = JobState()
    delays = []
    for i in range(2):
        d = run(state, code=1, now=T0 + i * 10)
        assert d.action == "restart"
        delays.append(d.delay)
    assert delays == [30, 60]


def test_the_circuit_opens_after_too_many_crashes_in_the_window_then_half_opens_after_cooldown():
    state = JobState()
    for i in range(2):
        assert run(state, code=1, now=T0 + i).action == "restart"
    d = run(state, code=1, now=T0 + 3)
    assert d.action == "circuit_open" and d.delay == 1800 and state.circuit_open
    healthy = run(state, code=0, remaining=5, stop="budget", now=T0 + 3 + 1800)
    assert (
        healthy.action == "wait_next_day" and not state.circuit_open
    )  # a clean run closes the circuit


def test_old_crashes_outside_the_window_do_not_count():
    state = JobState()
    for i in range(2):
        run(state, code=1, now=T0 + i)
    d = run(state, code=1, now=T0 + 7200)
    assert d.action == "restart" and d.delay == 30


def test_a_quick_clean_exit_with_work_left_is_an_early_exit_that_backs_off_and_escalates():
    state = JobState()
    first = run(state, code=0, ran=2, now=T0)
    assert first.action == "restart" and first.reason == "early_exit" and first.delay >= 30
    run(state, code=0, ran=2, now=T0 + 40)
    third = run(state, code=0, ran=2, now=T0 + 80)
    assert (
        third.action == "circuit_open"
    )  # a job that keeps exiting at once is broken, however politely it exits


def test_a_slow_clean_exit_with_work_left_just_restarts_soon():
    d = run(code=0, ran=900)
    assert d.action == "restart" and d.delay <= 30 and d.reason == "exited_with_work_left"


@pytest.mark.parametrize("code", [-9, -15, 137, 143])
def test_being_killed_counts_as_a_crash(code):
    assert run(code=code).action == "restart"


def test_a_daily_job_that_exits_cleanly_waits_for_the_next_day_even_when_it_was_quick():
    d = decide(
        JobState(), P, exit_code=0, remaining=5, stop=None, ran_seconds=1, now=T0, daily=True
    )
    assert d.action == "wait_next_day" and d.reason == "daily_done"


def test_a_daily_job_that_crashes_is_still_retried_with_backoff():
    d = decide(
        JobState(), P, exit_code=1, remaining=5, stop=None, ran_seconds=1, now=T0, daily=True
    )
    assert d.action == "restart"


def test_an_interval_job_that_exits_cleanly_waits_its_interval():
    d = decide(
        JobState(), P, exit_code=0, remaining=1, stop=None, ran_seconds=1, now=T0, interval=300
    )
    assert d.action == "wait" and d.delay == 300 and d.reason == "interval_done"


def test_an_interval_job_that_crashes_is_still_retried_with_backoff():
    d = decide(
        JobState(), P, exit_code=1, remaining=1, stop=None, ran_seconds=1, now=T0, interval=300
    )
    assert d.action == "restart" and d.delay == 30


def test_a_degraded_stop_waits_for_the_next_day_like_a_budget_stop():
    d = decide(JobState(), P, exit_code=0, remaining=5, stop="degraded", ran_seconds=600, now=T0)
    assert d.action == "wait_next_day" and d.reason == "degraded"


def test_a_window_close_is_a_normal_stop_not_a_crash_and_restarts_immediately():
    state = JobState()
    d = decide(state, P, exit_code=0, remaining=5, stop="window", ran_seconds=3600, now=T0)
    assert (
        d.action == "restart" and d.delay == 0 and d.reason == "window_closed" and not state.crashes
    )
