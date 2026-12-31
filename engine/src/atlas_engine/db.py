"""Postgres access: pool creation, ordered SQL migrations, loopback guard."""

from __future__ import annotations

import asyncio
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from psycopg import AsyncConnection, sql
from psycopg_pool import AsyncConnectionPool

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
SCHEMA_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _check_host(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in LOOPBACK_HOSTS and os.environ.get("ATLAS_ALLOW_REMOTE_DB") != "1":
        raise ValueError(
            f"refusing non-loopback database host {host!r} (set ATLAS_ALLOW_REMOTE_DB=1)"
        )


async def create_pool(
    url: str, *, schema: str | None = None, max_size: int = 10
) -> AsyncConnectionPool:
    _check_host(url)
    if schema is not None and not SCHEMA_NAME.match(schema):
        raise ValueError(f"invalid schema name: {schema!r}")

    async def configure(conn: AsyncConnection) -> None:
        if schema:
            await conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            await conn.commit()

    pool = AsyncConnectionPool(url, min_size=1, max_size=max_size, configure=configure, open=False)
    await pool.open()
    return pool


async def migrate(pool: AsyncConnectionPool, directory: Path = MIGRATIONS_DIR) -> list[str]:
    applied: list[str] = []
    lock = "SELECT pg_advisory_lock(hashtext(current_schema() || ':migrate'))"
    unlock = "SELECT pg_advisory_unlock(hashtext(current_schema() || ':migrate'))"
    async with pool.connection() as conn:
        await conn.execute(lock)
        try:
            await conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migration ("
                "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            cur = await conn.execute("SELECT version FROM schema_migration")
            done = {row[0] for row in await cur.fetchall()}
            for path in sorted(Path(directory).glob("[0-9][0-9][0-9][0-9]_*.sql")):
                if path.stem in done:
                    continue
                await conn.execute(path.read_text())
                await conn.execute(
                    "INSERT INTO schema_migration (version) VALUES (%s)", (path.stem,)
                )
                applied.append(path.stem)
            await conn.commit()
        except BaseException:
            await conn.rollback()  # clear the aborted transaction so the real error surfaces
            raise
        finally:
            await conn.execute(unlock)
            await conn.commit()
    return applied


async def _cli(argv: list[str]) -> int:
    if argv != ["migrate"]:
        print("usage: python -m atlas_engine.db migrate", file=sys.stderr)
        return 2
    pool = await create_pool(os.environ["DATABASE_URL"])
    try:
        print("applied:", await migrate(pool) or "nothing")
    finally:
        await pool.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_cli(sys.argv[1:])))
