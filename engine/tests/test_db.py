import asyncio

import pytest

from atlas_engine.db import create_pool, migrate


async def test_migrate_is_idempotent(pool):
    first = await migrate(pool)
    second = await migrate(pool)
    assert first and first[0].startswith("0001")
    assert second == []


async def test_migrate_concurrent_callers_apply_once(database_url, schema_name):
    pool_a = await create_pool(database_url, schema=schema_name)
    pool_b = await create_pool(database_url, schema=schema_name)
    try:
        applied_a, applied_b = await asyncio.gather(migrate(pool_a), migrate(pool_b))
    finally:
        await pool_a.close()
        await pool_b.close()
    assert sorted(applied_a + applied_b) == sorted(set(applied_a + applied_b))
    assert len(applied_a + applied_b) >= 1


async def test_pool_refuses_non_loopback_url_by_default(monkeypatch):
    monkeypatch.delenv("ATLAS_ALLOW_REMOTE_DB", raising=False)
    with pytest.raises(ValueError, match="loopback"):
        await create_pool("postgresql://u:p@db.example.com:5432/x")


async def test_schema_names_are_validated(database_url):
    with pytest.raises(ValueError, match="schema"):
        await create_pool(database_url, schema="x; drop schema public cascade")


async def test_a_failing_migration_surfaces_its_own_error(pool, tmp_path):
    import psycopg

    (tmp_path / "0001_bad.sql").write_text("SELECT 1/0;")
    with pytest.raises(psycopg.errors.DivisionByZero):
        await migrate(pool, tmp_path)
