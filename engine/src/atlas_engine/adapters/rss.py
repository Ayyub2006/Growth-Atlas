"""RSS and Atom feeds: headline and link only, never article bodies."""

from __future__ import annotations

from collections.abc import Iterable

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds, make_record
from atlas_engine.adapters.xmlutil import child_text, local, parse_xml
from atlas_engine.config import SourceConfig


class RssAdapter:
    name = "rss"
    version = "1"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        return []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        expect_kinds(snap, {"rss", "xml", "sitemap"})
        root = parse_xml(snap.body)
        if root is None:
            return []
        records = []
        for element in root.iter():
            if local(element.tag) not in ("item", "entry"):
                continue
            fields = {"title": child_text(element, "title"), "link": self._link(element)}
            published = child_text(element, "pubDate") or child_text(element, "published")
            fields["published"] = published
            fields = {k: v for k, v in fields.items() if v}
            if "title" in fields and _wanted(fields["title"], src):
                records.append(make_record(self, snap, "news_item", fields))
        return records

    @staticmethod
    def _link(element) -> str | None:
        text = child_text(element, "link")
        if text:
            return text
        for child in element:
            if local(child.tag) == "link" and child.get("href"):
                return child.get("href")
        return None


def _wanted(title: str, src: SourceConfig | None) -> bool:
    """With `options.keywords`, keep only items whose title mentions one of them (case-insensitive)."""
    keywords = (src.options.get("keywords") if src else None) or []
    lowered = title.lower()
    return not keywords or any(word.lower() in lowered for word in keywords)
