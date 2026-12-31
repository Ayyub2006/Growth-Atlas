"""Parsed records. Idempotent per (snapshot, adapter version, position) so reparsing is safe."""

from __future__ import annotations

import json
from collections.abc import Sequence

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from atlas_engine.adapters.base import Record
from atlas_engine.redact import redact_contacts, redact_fields


def _dumps(value) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


class RecordStore:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def save(self, records: Sequence[Record]) -> int:
        inserted = 0
        async with self._pool.connection() as conn:
            for ordinal, record in enumerate(records):
                cur = await conn.execute(
                    "INSERT INTO record (source_id, url, kind, fields, observed_at, "
                    "snapshot_sha256, adapter_version, ordinal) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (source_id, url, snapshot_sha256, adapter_version, ordinal) DO NOTHING",
                    (
                        record.source_id,
                        redact_contacts(record.url)[0],
                        record.kind,
                        Jsonb(redact_fields(dict(record.fields)), dumps=_dumps),
                        record.observed_at,
                        record.snapshot_sha256,
                        record.adapter_version,
                        ordinal,
                    ),
                )
                inserted += cur.rowcount
        return inserted

    async def count_new_listings(self, source_id: str, records: Sequence[Record]) -> int:
        """How many cards (identified by link and title) this source has not stored before; cards without a link or title are ignored."""
        keys = [(r.fields.get("link"), r.fields.get("title")) for r in records]
        keys = [(link, title) for link, title in keys if link and title]
        if not keys:
            return 0
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT count(*) FROM unnest(%s::text[], %s::text[]) AS t(link, title) WHERE NOT EXISTS ("
                "SELECT 1 FROM record r WHERE r.source_id = %s AND r.fields @> jsonb_build_object('link', t.link, 'title', t.title))",
                ([k[0] for k in keys], [k[1] for k in keys], source_id),
            )
            return (await cur.fetchone())[0]
