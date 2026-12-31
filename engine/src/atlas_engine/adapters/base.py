"""Adapter contract: seeds, link discovery and parsing of stored snapshots into records."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from atlas_engine.config import SourceConfig


@dataclass(frozen=True)
class ParsedSnapshot:
    source_id: str
    url: str
    status: int
    body: bytes
    content_type: str
    snapshot_sha256: str
    fetched_at: datetime
    kind: str = ""


class ParseFailed(ValueError):
    """The body is the right kind of document but cannot be parsed. Quarantined, never silent."""


class SniffMismatch(ValueError):
    """The body is not the kind of document this adapter reads (for example an HTML error page)."""


def expect_kinds(snap: ParsedSnapshot, kinds: set[str]) -> None:
    """Raise SniffMismatch when the sniffed kind is known and not one we parse."""
    if snap.kind and snap.kind not in kinds:
        raise SniffMismatch(f"expected {sorted(kinds)}, body is {snap.kind}")


@dataclass(frozen=True)
class Record:
    source_id: str
    url: str
    kind: str
    fields: Mapping
    observed_at: datetime
    snapshot_sha256: str
    adapter_version: str


class Adapter(Protocol):
    name: str
    version: str

    def seeds(self, src: SourceConfig) -> Iterable[str]: ...

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]: ...

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]: ...


def make_record(adapter: Adapter, snap: ParsedSnapshot, kind: str, fields: Mapping) -> Record:
    return Record(
        source_id=snap.source_id,
        url=snap.url,
        kind=kind,
        fields=fields,
        observed_at=snap.fetched_at,
        snapshot_sha256=snap.snapshot_sha256,
        adapter_version=adapter.version,
    )
