"""AUDA notices: discover notice PDFs from HTML pages, turn each extracted PDF into one fact record (no contacts, no images)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from urllib.parse import unquote, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.adapters.base import ParsedSnapshot, Record, make_record
from atlas_engine.config import SourceConfig
from atlas_engine.formats.values.common import digits_to_ascii

MAX_TEXT = 200_000
MAX_LINKS = 2000
SCHEME = re.compile(
    r"(?:\b|(?<=[a-z]))(?:(?:D\.?\s?)?T\.?\s?P\.?\s?S\.?|Town\s+Planning\s+Scheme)[^\d\n]{0,8}?(\d{1,4})\b",
    re.IGNORECASE,
)
AREA = re.compile(
    r"\b(\d{1,7}(?:[.,]\d{1,4})?)\s*(hectares?|hect\.?|ha|sq\.?\s?m(?:tr?s?)?\.?|sq\.?\s?metres?)\b",
    re.IGNORECASE,
)
DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](20\d{2})\b")
STATUS = ("draft", "preliminary", "final", "sanctioned", "sanction", "notice", "corrigendum")
MAX_FINDINGS = 25


def _first_date(text: str) -> str | None:
    for day, month, year in DATE.findall(text[:5000]):
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            continue
    return None


def _schemes(text: str, file_name: str) -> list[str]:
    """Scheme numbers from the text and, for scanned or garbled PDFs, the file name; Gujarati digits are read."""
    found = {m for source in (text, file_name) for m in SCHEME.findall(digits_to_ascii(source))}
    return sorted(found, key=int)


class AudaNoticeAdapter:
    name = "auda_notice"
    version = "2"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        if snap.kind != "html":
            return []
        tree = LexborHTMLParser(snap.body.decode("utf-8", errors="replace"))
        found: dict[str, None] = {}
        for node in tree.css("a[href]")[:MAX_LINKS]:
            url = urljoin(snap.url, node.attributes.get("href") or "")
            parts = urlsplit(url)
            if parts.scheme in ("http", "https") and parts.path.lower().endswith(".pdf"):
                found[parts._replace(scheme="https").geturl()] = None
        return list(found)

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        if snap.kind not in ("pdf", "text"):
            return []
        text = snap.body.decode("utf-8", errors="replace")[:MAX_TEXT]
        lowered = text.lower()
        file_name = unquote(urlsplit(snap.url).path.rsplit("/", 1)[-1])
        fields = {
            "file_name": file_name,
            "scheme_numbers": _schemes(text, file_name)[:MAX_FINDINGS],
            "status_words": [w for w in STATUS if w in lowered][:MAX_FINDINGS],
            "area_text": [f"{n} {unit.lower()}" for n, unit in AREA.findall(text)][:MAX_FINDINGS],
            "document_date": _first_date(text),
            "char_count": len(text),
        }
        return [make_record(self, snap, "auda_notice", fields)]
