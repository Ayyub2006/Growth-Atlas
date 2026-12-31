"""Persistence of intake file profiles: the baseline each producer's next file is compared against."""

from __future__ import annotations

import json
from datetime import date


async def save_file(
    pool,
    sha: str,
    producer: str,
    as_of: date,
    profile: dict,
    *,
    held: bool,
    hold_reasons: list[str],
) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO intake_file (file_sha256, producer, as_of, rows, profile, held, hold_reasons) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (file_sha256) DO NOTHING",
            (
                sha,
                producer,
                as_of,
                int(profile.get("rows", 0)),
                json.dumps(profile),
                held,
                hold_reasons,
            ),
        )


async def latest_profile(pool, producer: str) -> dict | None:
    """The newest profile of a file that was accepted (a held file is never a baseline)."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT profile FROM intake_file WHERE producer = %s AND NOT held ORDER BY as_of DESC, created_at DESC LIMIT 1",
            (producer,),
        )
        row = await cur.fetchone()
    return row[0] if row else None
