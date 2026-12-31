from datetime import timedelta

import pytest

from atlas_engine.quarantine import Quarantine


@pytest.fixture
def q(db, wall):
    return Quarantine(db, clock=wall)


async def rows(
    db, sql="SELECT stage, error_code, status, attempts, detail, raw_excerpt, url FROM quarantine"
):
    async with db.connection() as conn:
        return await (await conn.execute(sql)).fetchall()


async def test_add_stores_a_row_with_a_reason(q, db):
    await q.add(
        source_id="s",
        url="https://e.com/a",
        snapshot_sha256="abc",
        stage="parse",
        error_code="selector_broke",
        detail="no price card",
    )
    [row] = await rows(db)
    assert row[:4] == ("parse", "selector_broke", "open", 1)


async def test_the_same_failure_increments_attempts_instead_of_duplicating(q, db, wall):
    for _ in range(3):
        await q.add(
            source_id="s",
            url="https://e.com/a",
            snapshot_sha256="abc",
            stage="parse",
            error_code="x",
        )
        wall.advance(minutes=1)
    [row] = await rows(db)
    assert row[3] == 3
    first, last = (await rows(db, "SELECT first_seen, last_seen FROM quarantine"))[0]
    assert last - first == timedelta(minutes=2)


async def test_different_stages_are_separate_rows(q, db):
    for stage in ("parse", "store"):
        await q.add(
            source_id="s", url="https://e.com/a", snapshot_sha256="abc", stage=stage, error_code="x"
        )
    assert len(await rows(db)) == 2


async def test_contacts_never_reach_the_table_and_redaction_precedes_truncation(q, db):
    await q.add(
        source_id="s",
        url="https://e.com/a?tel=9825012345",
        snapshot_sha256="abc",
        stage="parse",
        error_code="x",
        detail="owner a@b.com " + "x" * 600,
        raw_excerpt="call 9825012345 " + "y" * 900,
    )
    [row] = await rows(db)
    blob = " ".join(str(v) for v in row)
    for leaked in ("9825012345", "a@b.com", "a@b", "b.com"):
        assert leaked not in blob
    assert len(row[4]) <= 500 and len(row[5]) <= 500


async def test_resolve_marks_rows_fixed_and_counts_open(q, db):
    await q.add(
        source_id="s", url="https://e.com/a", snapshot_sha256="abc", stage="parse", error_code="x"
    )
    await q.add(
        source_id="s", url="https://e.com/b", snapshot_sha256="def", stage="parse", error_code="x"
    )
    assert await q.count_open("s") == 2
    await q.resolve(snapshot_sha256="abc", stage="parse")
    assert await q.count_open("s") == 1


async def test_an_unfetchable_url_still_quarantines_without_crashing(q, db):
    await q.add(
        source_id="s",
        url="javascript:alert(1)",
        snapshot_sha256=None,
        stage="extract",
        error_code="bad_url",
    )
    assert len(await rows(db)) == 1
