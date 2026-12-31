from datetime import UTC, datetime, timedelta

import pytest

from atlas_engine.formats.project_store import upsert_project

T0 = datetime(2026, 11, 24, 22, 0, tzinfo=UTC)


def row(status="ongoing", observed_at=T0, version=1, **kw):
    base = {
        "prj_reg_id": 17188,
        "source_id": "gujrera",
        "name": "Sun Aspire",
        "status": status,
        "units": [],
        "flags": [],
        "amendments": [],
        "extensions": [],
        "confidence": 1.0,
        "needs_review": False,
        "usable": True,
        "parser_version": version,
        "observed_at": observed_at,
        "snapshot_sha256": "sha",
    }
    return {**base, **kw}


async def status_of(db):
    async with db.connection() as conn:
        cur = await conn.execute("SELECT status, flags FROM project WHERE prj_reg_id = 17188")
        return await cur.fetchone()


@pytest.mark.asyncio
async def test_insert_then_same_snapshot_is_idempotent(db):
    async with db.connection() as conn:
        assert await upsert_project(conn, row()) is True
        await upsert_project(conn, row())
    assert (await status_of(db))[0] == "ongoing"


@pytest.mark.asyncio
async def test_newer_snapshot_wins_and_older_never_regresses(db):
    async with db.connection() as conn:
        await upsert_project(conn, row(status="ongoing"))
        assert await upsert_project(
            conn, row(status="completed", observed_at=T0 + timedelta(days=1))
        )
        assert (
            await upsert_project(conn, row(status="new", observed_at=T0 - timedelta(days=1)))
            is False
        )
    assert (await status_of(db))[0] == "completed"


@pytest.mark.asyncio
async def test_higher_parser_version_replaces_even_with_an_older_snapshot_time(db):
    async with db.connection() as conn:
        await upsert_project(conn, row(status="ongoing", version=1))
        await upsert_project(
            conn, row(status="completed", version=2, observed_at=T0 - timedelta(hours=1))
        )
    assert (await status_of(db))[0] == "completed"


@pytest.mark.asyncio
async def test_array_and_json_columns_round_trip(db):
    async with db.connection() as conn:
        await upsert_project(conn, row(flags=["pin:blank"], units=[{"class": "residential"}]))
    assert (await status_of(db))[1] == ["pin:blank"]
