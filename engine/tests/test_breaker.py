import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from atlas_engine.breaker import Breaker


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def breaker(db, clock):
    return Breaker(db, clock=clock)


async def trip(breaker, host="h", n=3, kind="blocked"):
    for _ in range(n):
        await breaker.record(host, kind)


async def test_three_blocks_open_the_breaker_for_an_hour(breaker, clock):
    assert await breaker.allow("h")
    await trip(breaker)
    assert await breaker.state("h") == "open"
    assert not await breaker.allow("h")
    clock.now += timedelta(minutes=59)
    assert not await breaker.allow("h")


async def test_rate_limited_counts_like_blocked(breaker):
    await trip(breaker, kind="rate_limited")
    assert await breaker.state("h") == "open"


async def test_success_resets_the_streak(breaker):
    await trip(breaker, n=2)
    await breaker.record("h", "ok")
    await trip(breaker, n=2)
    assert await breaker.state("h") == "closed"


async def test_server_errors_do_not_trip_the_breaker(breaker):
    await trip(breaker, n=10, kind="server_error")
    assert await breaker.state("h") == "closed"


async def test_single_probe_after_cooldown_then_close_on_success(breaker, clock):
    await trip(breaker)
    clock.now += timedelta(hours=1, seconds=1)
    assert await breaker.state("h") == "half_open"
    assert await breaker.allow("h")
    assert not await breaker.allow("h")
    await breaker.record("h", "ok")
    assert await breaker.state("h") == "closed"
    assert await breaker.allow("h")


async def test_failed_probe_reopens_with_doubled_cooldown(breaker, clock):
    await trip(breaker)
    clock.now += timedelta(hours=1, seconds=1)
    assert await breaker.allow("h")
    await breaker.record("h", "blocked")
    clock.now += timedelta(hours=1, seconds=1)
    assert not await breaker.allow("h")
    clock.now += timedelta(hours=1)
    assert await breaker.allow("h")


async def test_cooldown_is_capped_at_24_hours(breaker, clock):
    await trip(breaker)
    for _ in range(8):
        clock.now += timedelta(hours=25)
        assert await breaker.allow("h")
        await breaker.record("h", "blocked")
    clock.now += timedelta(hours=24, seconds=1)
    assert await breaker.allow("h")


async def test_probe_mode_threshold_of_one(breaker):
    await breaker.record("h", "blocked", threshold=1)
    assert await breaker.state("h") == "open"


async def test_hosts_are_independent(breaker):
    await trip(breaker, host="a")
    assert await breaker.allow("b")


async def test_only_one_of_many_concurrent_callers_gets_the_probe(breaker, clock):
    await trip(breaker)
    clock.now += timedelta(hours=1, seconds=1)
    results = await asyncio.gather(*(breaker.allow("h") for _ in range(10)))
    assert sum(results) == 1


async def test_stuck_probe_is_reclaimed_after_ten_minutes(breaker, clock):
    await trip(breaker)
    clock.now += timedelta(hours=1, seconds=1)
    assert await breaker.allow("h")
    clock.now += timedelta(minutes=11)
    assert await breaker.allow("h")
