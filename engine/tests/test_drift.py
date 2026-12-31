import pytest

from atlas_engine.formats.drift import DriftMonitor

ALL = ("title", "price", "area", "bhk", "locality", "listed", "link")


def filled(**overrides):
    base = {"title": 20, "price": 18, "area": 18, "locality": 19, "link": 20}
    return {**base, **overrides}


@pytest.fixture
def monitor(db, wall):
    return DriftMonitor(db, clock=wall)


async def history(monitor, wall, runs=6, cards=20, **overrides):
    for run_id in range(1, runs + 1):
        await monitor.observe("s", run_id, cards, filled(**overrides), {})
        wall.advance(hours=1)


async def test_cold_start_runs_are_recorded_but_never_judged(monitor, wall, db):
    warnings = await monitor.observe("s", 1, 20, filled(price=0), {})
    assert warnings == []
    async with db.connection() as conn:
        assert (await (await conn.execute("SELECT count(*) FROM drift_observation")).fetchone())[
            0
        ] == 1


async def test_a_price_collapse_after_enough_history_is_a_blocking_warning(monitor, wall):
    await history(monitor, wall)
    warnings = await monitor.observe("s", 7, 20, filled(price=2), {})
    assert [(w.field, w.code, w.severity) for w in warnings] == [
        ("price", "fill_rate_drop", "block")
    ]


async def test_a_non_critical_field_dropping_only_warns(monitor, wall):
    await history(monitor, wall)
    warnings = await monitor.observe("s", 7, 20, filled(area=1), {})
    assert [(w.field, w.severity) for w in warnings] == [("area", "warn")]


async def test_small_runs_are_never_judged(monitor, wall):
    await history(monitor, wall)
    assert await monitor.observe("s", 7, 9, filled(price=0, title=0), {}) == []


async def test_normal_variation_does_not_warn(monitor, wall):
    await history(monitor, wall)
    assert await monitor.observe("s", 7, 20, filled(price=14, area=13), {}) == []


async def test_a_field_that_was_never_present_cannot_drop(monitor, wall):
    await history(monitor, wall)
    assert await monitor.observe("s", 7, 20, filled(bhk=0), {}) == []


async def test_a_shift_to_a_fallback_selector_is_a_warning(monitor, wall):
    for run_id in range(1, 7):
        await monitor.observe("s", run_id, 20, filled(), {"price": {0: 18}})
        wall.advance(hours=1)
    warnings = await monitor.observe("s", 7, 20, filled(), {"price": {1: 18}})
    assert [(w.field, w.code, w.severity) for w in warnings] == [
        ("price", "selector_fallback_shift", "warn")
    ]


async def test_sources_do_not_share_history(monitor, wall):
    await history(monitor, wall)
    assert await monitor.observe("other", 1, 20, filled(price=0), {}) == []


async def test_one_odd_past_run_does_not_poison_the_median(monitor, wall):
    await history(monitor, wall, runs=3)
    await monitor.observe("s", 4, 20, filled(price=0), {})
    await history(monitor, wall, runs=4)
    warnings = await monitor.observe("s", 9, 20, filled(price=17), {})
    assert warnings == []


async def test_zero_cards_after_enough_history_is_a_blocking_warning(monitor, wall):
    await history(monitor, wall)
    warnings = await monitor.observe("s", 7, 0, {}, {})
    assert [(w.field, w.code, w.severity) for w in warnings] == [("cards", "zero_cards", "block")]


async def test_zero_cards_during_cold_start_is_not_judged(monitor, wall):
    await history(monitor, wall, runs=3)
    assert await monitor.observe("s", 4, 0, {}, {}) == []


async def test_zero_card_runs_do_not_become_the_baseline(monitor, wall):
    await history(monitor, wall)
    for run_id in range(7, 12):
        await monitor.observe("s", run_id, 0, {}, {})
    assert [w.code for w in await monitor.observe("s", 12, 0, {}, {})] == ["zero_cards"]


async def test_blocked_runs_never_become_the_baseline(monitor, wall):
    await history(monitor, wall)
    for run_id in range(7, 14):
        warnings = await monitor.observe("s", run_id, 20, filled(price=0), {})
        assert [w.severity for w in warnings] == ["block"], run_id
