import pytest

from atlas_engine.pacing import AdaptivePacer


def test_it_starts_at_the_base_delay():
    assert AdaptivePacer(base=3.0, ceiling=30.0).delay() == 3.0


def test_an_error_doubles_the_delay_up_to_the_ceiling():
    p = AdaptivePacer(base=3.0, ceiling=10.0)
    p.observe(latency=0.5, ok=False)
    assert p.delay() == 6.0
    p.observe(latency=0.5, ok=False)
    p.observe(latency=0.5, ok=False)
    assert p.delay() == 10.0


def test_throttling_statuses_are_treated_as_errors_even_when_the_request_returned():
    p = AdaptivePacer(base=2.0, ceiling=60.0)
    p.observe_status(429, latency=0.3)
    assert p.delay() == 4.0
    p.observe_status(503, latency=0.3)
    assert p.delay() == 8.0
    p.observe_status(200, latency=0.3)
    assert p.delay() == 8.0  # a single success does not undo a slowdown


def test_sustained_health_recovers_toward_the_base_delay_gradually():
    p = AdaptivePacer(base=3.0, ceiling=30.0, recover_after=10)
    for _ in range(3):
        p.observe(latency=0.4, ok=False)
    slowed = p.delay()
    assert slowed == 24.0
    for _ in range(10):
        p.observe(latency=0.4, ok=True)
    assert 3.0 < p.delay() < slowed
    for _ in range(200):
        p.observe(latency=0.4, ok=True)
    assert p.delay() == 3.0


def test_a_latency_spike_against_the_recent_median_slows_down_before_errors_appear():
    p = AdaptivePacer(base=3.0, ceiling=30.0, window=20)
    for _ in range(20):
        p.observe(latency=0.4, ok=True)
    assert p.delay() == 3.0
    for _ in range(3):
        p.observe(latency=4.0, ok=True)  # ten times slower than usual: the server is struggling
    assert p.delay() > 3.0


def test_the_delay_never_drops_below_the_base_or_exceeds_the_ceiling():
    p = AdaptivePacer(base=3.0, ceiling=12.0, recover_after=1)
    for _ in range(500):
        p.observe(latency=0.1, ok=True)
    assert p.delay() == 3.0
    for _ in range(50):
        p.observe(latency=0.1, ok=False)
    assert p.delay() == 12.0


@pytest.mark.parametrize("latency", [0.0, -1.0, float("inf"), float("nan")])
def test_hostile_latency_values_never_raise(latency):
    p = AdaptivePacer(base=3.0, ceiling=30.0)
    p.observe(latency=latency, ok=True)
    assert 3.0 <= p.delay() <= 30.0


def test_escalations_are_counted_so_a_degrading_source_can_stop_the_run():
    p = AdaptivePacer(base=3.0, ceiling=100.0)
    assert p.escalations == 0
    p.observe(latency=0.4, ok=False)
    p.observe(latency=0.4, ok=False)
    assert p.escalations == 2
    p2 = AdaptivePacer(base=3.0, ceiling=100.0)
    for _ in range(12):
        p2.observe(latency=0.4, ok=True)
    for _ in range(3):
        p2.observe(latency=1.0, ok=True)  # 2.5x the median: past the 2x trigger
    assert p2.escalations == 1


def test_retry_after_raises_the_delay_to_at_least_that_value_within_the_ceiling():
    p = AdaptivePacer(base=3.0, ceiling=60.0)
    p.observe_status(429, latency=0.2, retry_after=20)
    assert p.delay() >= 20
    p.observe_status(503, latency=0.2, retry_after=9999)
    assert p.delay() == 60.0  # a hostile or huge value is capped at the ceiling


def test_tiny_absolute_latencies_never_count_as_a_spike_however_large_the_ratio():
    p = AdaptivePacer(base=3.0, ceiling=30.0, window=20)
    for _ in range(20):
        p.observe(latency=0.001, ok=True)
    for _ in range(10):
        p.observe(latency=0.02, ok=True)  # 20x the median, but still only 20 ms
    assert p.delay() == 3.0 and p.escalations == 0
