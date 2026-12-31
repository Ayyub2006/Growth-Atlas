"""Database side of projection: records in, typed `listing_observation` rows out.

A usable record is upserted (only when the parser version is newer). An unusable record is
quarantined with its position so it can be replayed. Nothing here is a crawl: it only reads
records that are already stored.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from atlas_engine.config import CANONICAL_FIELDS, SourceConfig
from atlas_engine.formats.project import project_listing
from atlas_engine.formats.values.locality import Gazetteer, load_gazetteer
from atlas_engine.quarantine import Quarantine
from atlas_engine.redact import redact_contacts

PROJECT_KINDS = ("listing_card", "project")
SCALARS = (
    "title",
    "price_inr",
    "price_low",
    "price_high",
    "price_basis",
    "price_per_sqft",
    "area_sqft",
    "area_kind",
    "bhk",
    "bhk_kind",
    "listed_date",
    "listed_granularity",
    "locality_key",
    "locality_score",
    "needs_review",
    "usable",
    "parser_version",
)
JSON_COLUMNS = ("areas", "raw", "meta", "extra", "issues")
COLUMNS = (
    "record_id",
    "run_id",
    "source_id",
    "url",
    "observed_at",
    "snapshot_sha256",
    *SCALARS,
    *JSON_COLUMNS,
    "projected_at",
)
_UPDATES = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS if c != "record_id")
UPSERT = (
    f"INSERT INTO listing_observation ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    f"ON CONFLICT (record_id) DO UPDATE SET {_UPDATES} "
    "WHERE EXCLUDED.parser_version > listing_observation.parser_version"
)


def _dumps(value) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class ProjectionSummary:
    cards: int = 0
    projected: int = 0
    unusable: int = 0
    unchanged: int = 0
    review: int = 0
    filled: Counter = field(default_factory=Counter)
    winners: dict[str, dict[int, int]] = field(default_factory=dict)

    def merge(self, other: ProjectionSummary) -> None:
        self.cards += other.cards
        self.projected += other.projected
        self.unusable += other.unusable
        self.unchanged += other.unchanged
        self.review += other.review
        self.filled.update(other.filled)
        for name, counts in other.winners.items():
            mine = self.winners.setdefault(name, {})
            for index, n in counts.items():
                mine[index] = mine.get(index, 0) + n


class Projector:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        quarantine: Quarantine,
        *,
        gazetteer_dir: Path,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self._pool = pool
        self._quarantine = quarantine
        self._dir = Path(gazetteer_dir)
        self._clock = clock
        self._gazetteers: dict[str, Gazetteer] = {}

    def _gazetteer(self, src: SourceConfig) -> Gazetteer | None:
        if not src.gazetteer:
            return None
        if src.gazetteer not in self._gazetteers:
            self._gazetteers[src.gazetteer] = load_gazetteer(self._dir / f"{src.gazetteer}.yaml")
        return self._gazetteers[src.gazetteer]

    async def project_snapshot(
        self,
        src: SourceConfig,
        sha: str,
        adapter_version: str,
        *,
        run_id: int | None,
        url: str | None = None,
    ) -> ProjectionSummary:
        gazetteer = self._gazetteer(src)
        rows = await self._records(src.id, sha, adapter_version, url)
        summary = ProjectionSummary(cards=len(rows))
        for record_id, record_url, kind, fields, observed_at, ordinal in rows:
            projection = project_listing(fields, kind, src, observed_at, gazetteer)
            summary.filled.update(projection.filled)
            for name, index in projection.winners.items():
                counts = summary.winners.setdefault(name, {})
                counts[index] = counts.get(index, 0) + 1
            if projection.usable:
                written = await self._upsert(
                    record_id, run_id, src, record_url, observed_at, sha, projection.row
                )
                if written:
                    summary.projected += 1
                    summary.review += projection.needs_review
                else:
                    summary.unchanged += 1
            else:
                summary.unusable += 1
                await self._quarantine.add(
                    source_id=src.id,
                    url=record_url,
                    snapshot_sha256=sha,
                    stage="project",
                    error_code="unusable_record",
                    ordinal=ordinal,
                    detail=",".join(f"{i.field}:{i.code}" for i in projection.issues),
                )
        return summary

    async def project_all(
        self, src: SourceConfig, since: datetime | None = None
    ) -> ProjectionSummary:
        """Backfill: project every stored listing record of a source. Idempotent."""
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT DISTINCT snapshot_sha256, adapter_version, url FROM record "
                "WHERE source_id = %s AND kind = ANY(%s) AND (%s::timestamptz IS NULL OR observed_at >= %s) "
                "ORDER BY 1, 2, 3",
                (src.id, list(PROJECT_KINDS), since, since),
            )
            targets = await cur.fetchall()
        total = ProjectionSummary()
        for sha, version, url in targets:
            total.merge(await self.project_snapshot(src, sha, version, run_id=None, url=url))
        return total

    async def retract_run(self, src: SourceConfig, run_id: int) -> int:
        """Pull a drifted run's typed rows out of CORE (staging records stay) and queue them for replay.

        Quarantine rows are written FIRST: if that fails nothing is deleted, so data is never lost.
        """
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT DISTINCT snapshot_sha256, url FROM listing_observation "
                "WHERE run_id = %s AND source_id = %s",
                (run_id, src.id),
            )
            targets = await cur.fetchall()
        for sha, url in targets:
            await self._quarantine.add(
                source_id=src.id,
                url=url,
                snapshot_sha256=sha,
                stage="drift",
                error_code="drift_block",
                detail="source markup drifted; typed rows withheld until reviewed or replayed",
            )
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "DELETE FROM listing_observation WHERE run_id = %s AND source_id = %s",
                (run_id, src.id),
            )
            return cur.rowcount

    async def _records(self, source_id: str, sha: str, version: str, url: str | None):
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, url, kind, fields, observed_at, ordinal FROM record "
                "WHERE source_id = %s AND snapshot_sha256 = %s AND adapter_version = %s "
                "AND kind = ANY(%s) AND (%s::text IS NULL OR url = %s) ORDER BY ordinal",
                (source_id, sha, version, list(PROJECT_KINDS), url, url),
            )
            return await cur.fetchall()

    async def _upsert(self, record_id, run_id, src, url, observed_at, sha, row) -> bool:
        values = [
            record_id,
            run_id,
            src.id,
            redact_contacts(url)[0],
            observed_at,
            sha,
            *(row[c] for c in SCALARS),
            *(Jsonb(row[c], dumps=_dumps) for c in JSON_COLUMNS),
            self._clock(),
        ]
        async with self._pool.connection() as conn:
            cur = await conn.execute(UPSERT, values)
            return cur.rowcount == 1


__all__ = ["CANONICAL_FIELDS", "ProjectionSummary", "Projector"]
