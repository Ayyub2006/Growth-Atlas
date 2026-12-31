from datetime import date

import pytest

from atlas_engine.intake_store import latest_profile, save_file


@pytest.mark.asyncio
async def test_the_latest_accepted_profile_of_a_producer_is_the_baseline(db):
    await save_file(
        db, "a" * 64, "p", date(2026, 11, 24), {"rows": 10}, held=False, hold_reasons=[]
    )
    await save_file(
        db, "b" * 64, "p", date(2026, 11, 25), {"rows": 12}, held=False, hold_reasons=[]
    )
    await save_file(
        db,
        "c" * 64,
        "p",
        date(2026, 11, 26),
        {"rows": 1},
        held=True,
        hold_reasons=["row count changed"],
    )
    await save_file(
        db, "d" * 64, "other", date(2026, 11, 26), {"rows": 99}, held=False, hold_reasons=[]
    )
    assert (await latest_profile(db, "p"))["rows"] == 12  # held files never become the baseline
    assert await latest_profile(db, "nobody") is None


@pytest.mark.asyncio
async def test_saving_the_same_file_twice_is_idempotent(db):
    for _ in range(2):
        await save_file(
            db, "a" * 64, "p", date(2026, 11, 24), {"rows": 10}, held=False, hold_reasons=[]
        )
    async with db.connection() as conn:
        cur = await conn.execute("SELECT count(*) FROM intake_file")
        assert (await cur.fetchone())[0] == 1
