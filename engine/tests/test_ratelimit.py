import asyncio
import itertools
import random
from datetime import UTC, datetime

import pytest

from atlas_engine.ratelimit import HostLimiter, Outcome, parse_retry_after


class FakeTime:
    def __init__(self):
        self.t = 1000.0

    def clock(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.t += max(seconds, 0)


def make(ft: FakeTime, **kw) -> HostLimiter:
    defaults = {"min_interval": 3.0, "concurrency": 1, "jitter": 0.0}
    return HostLimiter(**{**defaults, **kw}, clock=ft.clock, sleeper=ft.sleep, rng=random.Random(1))


async def fetch_times(limiter: HostLimiter, ft: FakeTime, n: int, outcome: Outcome) -> list[float]:
    starts = []
    for _ in range(n):
        slot = await limiter.acquire("h")
        starts.append(ft.t)
        slot.release(outcome)
    return starts


OK = Outcome(status=200, retry_after=None, elapsed=0.1)


async def test_enforces_min_interval_between_request_starts():
    ft = FakeTime()
    starts = await fetch_times(make(ft), ft, 4, OK)
    assert [round(b - a, 3) for a, b in itertools.pairwise(starts)] == [3.0] * 3


async def test_jitter_only_ever_adds_so_the_floor_is_never_undercut():
    ft = FakeTime()
    starts = await fetch_times(make(ft, jitter=0.3), ft, 60, OK)
    gaps = [b - a for a, b in itertools.pairwise(starts)]
    assert all(3.0 - 1e-9 <= g <= 3.0 * 1.3 + 1e-9 for g in gaps)
    assert len({round(g, 6) for g in gaps}) > 1


async def test_crawl_delay_floor_is_never_undercut_with_jitter():
    ft = FakeTime()
    limiter = make(ft, jitter=0.3)
    limiter.raise_floor("h", 20.0)
    starts = await fetch_times(limiter, ft, 40, OK)
    assert min(b - a for a, b in itertools.pairwise(starts)) >= 20.0 - 1e-9


async def test_a_cancelled_wait_does_not_leak_the_concurrency_slot():
    calls = 0

    async def sleeper(seconds):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.Event().wait()

    limiter = HostLimiter(min_interval=1.0, concurrency=1, jitter=0, sleeper=sleeper)
    (await limiter.acquire("h")).release(OK)
    waiting = asyncio.create_task(limiter.acquire("h"))
    await asyncio.sleep(0.05)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting
    slot = await asyncio.wait_for(limiter.acquire("h"), 1.0)
    slot.release(OK)


async def test_hosts_are_limited_independently():
    ft = FakeTime()
    limiter = make(ft)
    (await limiter.acquire("a")).release(OK)
    before = ft.t
    (await limiter.acquire("b")).release(OK)
    assert ft.t == before


async def test_concurrency_cap_is_enforced():
    limiter = HostLimiter(min_interval=0, concurrency=2, jitter=0, rng=random.Random(1))
    active = peak = 0

    async def work():
        nonlocal active, peak
        slot = await limiter.acquire("h")
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        slot.release(OK)

    await asyncio.gather(*(work() for _ in range(8)))
    assert peak == 2


async def test_interval_doubles_on_429_and_decays_after_successes():
    ft = FakeTime()
    limiter = make(ft)
    (await limiter.acquire("h")).release(Outcome(429, None, 0.1))
    assert limiter.interval("h") == 6.0
    (await limiter.acquire("h")).release(Outcome(503, None, 0.1))
    assert limiter.interval("h") == 12.0
    for _ in range(5):
        (await limiter.acquire("h")).release(OK)
    assert limiter.interval("h") == pytest.approx(10.8)


async def test_interval_is_capped_and_never_decays_below_base():
    ft = FakeTime()
    limiter = make(ft)
    for _ in range(12):
        (await limiter.acquire("h")).release(Outcome(429, None, 0.1))
    assert limiter.interval("h") == 300.0
    for _ in range(500):
        (await limiter.acquire("h")).release(OK)
    assert limiter.interval("h") == 3.0


async def test_retry_after_delays_the_next_request():
    ft = FakeTime()
    limiter = make(ft)
    (await limiter.acquire("h")).release(Outcome(429, 120.0, 0.1))
    before = ft.t
    (await limiter.acquire("h")).release(OK)
    assert ft.t - before >= 120.0


async def test_raise_floor_applies_a_crawl_delay():
    ft = FakeTime()
    limiter = make(ft)
    limiter.raise_floor("h", 10.0)
    starts = await fetch_times(limiter, ft, 3, OK)
    assert starts[2] - starts[1] == pytest.approx(10.0)
    limiter.raise_floor("h", 1.0)
    assert limiter.interval("h") == 10.0


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("120", 120.0),
        (" 7 ", 7.0),
        ("Fri, 20 Nov 2026 12:01:30 GMT", 90.0),
        ("Fri, 20 Nov 2026 11:00:00 GMT", 0.0),
        ("-5", 0.0),
        ("soon", None),
        ("", None),
        (None, None),
        ("999999", 3600.0),
    ],
)
def test_parse_retry_after(value, expected):
    now = datetime(2026, 11, 20, 12, 0, 0, tzinfo=UTC)
    assert parse_retry_after(value, now) == expected
