"""PDF notices arrive as extracted, redacted text; keep one document record per file."""

from __future__ import annotations

from collections.abc import Iterable

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds, make_record
from atlas_engine.config import SourceConfig

MAX_TEXT_CHARS = 20_000


class PdfTextAdapter:
    name = "pdf_text"
    version = "1"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        return []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        expect_kinds(snap, {"pdf", "text"})
        text = snap.body.decode("utf-8", errors="replace")
        fields = {
            "text": text[:MAX_TEXT_CHARS],
            "char_count": len(text),
            "line_count": text.count("\n") + 1 if text else 0,
        }
        return [make_record(self, snap, "document", fields)]
