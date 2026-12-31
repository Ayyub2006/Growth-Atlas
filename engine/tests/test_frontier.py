import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from atlas_engine.frontier import MAX_ATTEMPTS, Frontier


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def frontier(db, clock):
    return Frontier(db, clock=clock)


async def test_add_dedupes_by_fingerprint(frontier):
    assert await frontier.add("s", "https://example.com/a?utm_source=x&id=1")
    assert not await frontier.add("s", "https://EXAMPLE.com/a?id=1")
    assert await frontier.add("other", "https://example.com/a?id=1")
    assert (await frontier.counts("s"))["pending"] == 1


async def test_lease_respects_priority_and_not_before(frontier, clock):
    await frontier.add("s", "https://example.com/low", priority=0)
    await frontier.add("s", "https://example.com/high", priority=5)
    later = clock.now + timedelta(hours=1)
    await frontier.add("s", "https://example.com/future", priority=9, not_before=later)
    items = await frontier.lease("s", 5, worker_id="w1")
    assert [i.url for i in items] == ["https://example.com/high", "https://example.com/low"]
    clock.now = later + timedelta(seconds=1)
    assert [i.url for i in await frontier.lease("s", 5, worker_id="w1")] == [
        "https://example.com/future"
    ]


async def test_expired_lease_is_reclaimed_after_a_crash(frontier, clock):
    await frontier.add("s", "https://example.com/a")
    [item] = await frontier.lease("s", 1, lease_seconds=60, worker_id="crashed")
    assert await frontier.lease("s", 1, worker_id="w2") == []
    clock.now += timedelta(seconds=61)
    assert await frontier.reclaim_expired() == 1
    [again] = await frontier.lease("s", 1, worker_id="w2")
    assert again.id == item.id and again.attempts == 2


async def test_extend_keeps_a_lease_alive(frontier, clock):
    await frontier.add("s", "https://example.com/a")
    [item] = await frontier.lease("s", 1, lease_seconds=60, worker_id="w1")
    clock.now += timedelta(seconds=50)
    await frontier.extend(item.id, 60)
    clock.now += timedelta(seconds=50)
    assert await frontier.reclaim_expired() == 0


async def test_fail_backs_off_then_goes_dead(frontier, clock):
    await frontier.add("s", "https://example.com/a")
    for attempt in range(1, MAX_ATTEMPTS + 1):
        [item] = await frontier.lease("s", 1, worker_id="w")
        assert item.attempts == attempt
        await frontier.fail(item.id, retry_in=30.0, reason="boom")
        clock.now += timedelta(seconds=31)
    counts = await frontier.counts("s")
    assert counts["dead"] == 1 and counts["pending"] == 0


async def test_fail_without_retry_is_dead_immediately(frontier):
    await frontier.add("s", "https://example.com/a")
    [item] = await frontier.lease("s", 1, worker_id="w")
    await frontier.fail(item.id, retry_in=None, reason="blocked")
    assert (await frontier.counts("s"))["dead"] == 1


async def test_complete_marks_done_or_schedules_a_revisit(frontier, clock):
    await frontier.add("s", "https://example.com/once")
    await frontier.add("s", "https://example.com/panel")
    once, panel = await frontier.lease("s", 2, worker_id="w")
    await frontier.complete(once.id)
    await frontier.complete(panel.id, revisit_after=timedelta(days=7))
    counts = await frontier.counts("s")
    assert counts["done"] == 1 and counts["pending"] == 1
    assert await frontier.lease("s", 5, worker_id="w") == []
    clock.now += timedelta(days=7, seconds=1)
    [again] = await frontier.lease("s", 5, worker_id="w")
    assert again.url == "https://example.com/panel" and again.attempts == 1


async def test_concurrent_workers_lease_every_item_exactly_once(frontier):
    for i in range(200):
        await frontier.add("s", f"https://example.com/p/{i}")

    async def worker(name: str) -> list[int]:
        seen = []
        while batch := await frontier.lease("s", 7, worker_id=name):
            seen.extend(item.id for item in batch)
        return seen

    results = await asyncio.gather(*(worker(f"w{n}") for n in range(20)))
    flat = [i for part in results for i in part]
    assert len(flat) == 200 and len(set(flat)) == 200


async def test_release_returns_the_item_without_burning_an_attempt(frontier, clock):
    await frontier.add("s", "https://example.com/a")
    [item] = await frontier.lease("s", 1, worker_id="w")
    assert item.attempts == 1
    await frontier.release(item.id, retry_in=60.0)
    assert await frontier.lease("s", 1, worker_id="w") == []
    clock.now += timedelta(seconds=61)
    [again] = await frontier.lease("s", 1, worker_id="w")
    assert again.attempts == 1


async def test_fail_redacts_contacts_before_truncating_the_reason(frontier, db):
    await frontier.add("s", "https://example.com/a")
    [item] = await frontier.lease("s", 1, worker_id="w")
    await frontier.fail(item.id, retry_in=None, reason="x" * 195 + " call 9825012345 mail a@b.com")
    async with db.connection() as conn:
        stored = (await (await conn.execute("SELECT last_error FROM queue")).fetchone())[0]
    assert len(stored) <= 200
    for fragment in ("9825", "a@b", "b.com", "012345"):
        assert fragment not in stored


async def test_urls_that_contain_contacts_are_refused_not_stored(frontier):
    import pytest as _pytest

    from atlas_engine.frontier import ContactInUrl

    for url in (
        "https://example.com/c?email=a%40b.com",
        "https://example.com/c?tel=9825012345",
        "https://example.com/agent/a@b.com/profile",
    ):
        with _pytest.raises(ContactInUrl):
            await frontier.add("s", url)
    assert (await frontier.counts("s"))["pending"] == 0
