"""Immutable, content-addressed snapshots. Contacts are redacted before anything is stored.

Write order: temp file, fsync, rename, then the database row. A crash in between leaves
a harmless orphan file, never a row that points at nothing.

Snapshots hold redacted TEXT (not the original bytes: you cannot redact what you cannot read).
Replay therefore recovers from parser changes, not from decode changes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import zstandard
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from atlas_engine.formats.extract import ExtractFailed, UnsupportedContent, extract
from atlas_engine.redact import redact_contacts

WIPED_MARKER_MAX = 40  # a body this short that is only a redaction marker is a whole-page wipe
WIPED_MIN_ORIGINAL = 1000
from atlas_engine.urls import canonicalize, url_fingerprint

__all__ = ["ExtractFailed", "SnapshotRef", "SnapshotStore", "UnsupportedContent"]

SAFE_HEADERS = {
    "content-type",
    "content-length",
    "content-language",
    "etag",
    "last-modified",
    "date",
    "cache-control",
    "server",
}


@dataclass(frozen=True)
class SnapshotRef:
    id: int
    sha256: str
    byte_length: int
    content_type: str = ""
    sniffed_kind: str = ""


def _atomic_write(path: Path, data: bytes) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


class SnapshotStore:
    def __init__(self, pool: AsyncConnectionPool, root: Path):
        self._pool = pool
        self._root = Path(root)

    def _path(self, sha: str) -> Path:
        return self._root / sha[:2] / sha[2:4] / f"{sha}.zst"

    async def write(
        self,
        *,
        source_id: str,
        url: str,
        status: int,
        headers: dict[str, str],
        body: bytes,
        fetched_at: datetime,
        timings: dict,
        evidence_only: bool = False,
    ) -> SnapshotRef:
        lowered = {k.lower(): v for k, v in headers.items()}
        extracted = await extract(body, lowered.get("content-type"), url)
        redacted, contacts = redact_contacts(extracted.text)
        if (
            redacted.startswith("[REDACTED:")
            and len(redacted) < WIPED_MARKER_MAX
            and len(extracted.text) > WIPED_MIN_ORIGINAL
        ):
            raise ExtractFailed(
                f"redaction wiped the whole page ({len(extracted.text)} characters): refusing to store an empty snapshot"
            )
        data = redacted.encode("utf-8")
        sha = hashlib.sha256(data).hexdigest()
        packed = zstandard.ZstdCompressor(level=6).compress(data)
        await asyncio.to_thread(_atomic_write, self._path(sha), packed)
        safe = {k: v for k, v in lowered.items() if k in SAFE_HEADERS}
        stored_url, url_contacts = redact_contacts(canonicalize(url))
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO snapshot (source_id, url, fingerprint, status, sha256, byte_length, "
                "content_type, charset_original, redaction_count, headers, timings, "
                "evidence_only, fetched_at, decode) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    source_id,
                    stored_url,
                    url_fingerprint(url),
                    status,
                    sha,
                    len(data),
                    extracted.content_type,
                    extracted.charset,
                    len(contacts) + len(url_contacts),
                    Jsonb(safe),
                    Jsonb(json.loads(json.dumps(timings))),
                    evidence_only,
                    fetched_at,
                    Jsonb(extracted.meta),
                ),
            )
            (snapshot_id,) = await cur.fetchone()
        return SnapshotRef(
            snapshot_id, sha, len(data), extracted.content_type, extracted.sniffed_kind
        )

    async def latest_validators(self, source_id: str, url: str) -> dict[str, str]:
        """ETag / Last-Modified of the newest full (non-probe) snapshot of this URL."""
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT headers->>'etag', headers->>'last-modified' FROM snapshot "
                "WHERE source_id = %s AND fingerprint = %s AND status = 200 "
                "AND NOT evidence_only ORDER BY fetched_at DESC, id DESC LIMIT 1",
                (source_id, url_fingerprint(url)),
            )
            row = await cur.fetchone()
        if not row:
            return {}
        names = ("If-None-Match", "If-Modified-Since")
        return {name: value for name, value in zip(names, row, strict=True) if value}

    async def read(self, ref: SnapshotRef | str) -> bytes:
        sha = ref if isinstance(ref, str) else ref.sha256
        packed = await asyncio.to_thread(self._path(sha).read_bytes)
        return zstandard.ZstdDecompressor().decompress(packed)
