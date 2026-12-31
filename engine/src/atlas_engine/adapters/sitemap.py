"""Sitemap and sitemap-index discovery. Produces no records."""

from __future__ import annotations

from collections.abc import Iterable

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds
from atlas_engine.adapters.xmlutil import child_text, local, parse_xml
from atlas_engine.config import SourceConfig


class SitemapAdapter:
    name = "sitemap"
    version = "1"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        expect_kinds(snap, {"sitemap", "xml"})
        root = parse_xml(snap.body)
        if root is None:
            return []
        wanted = {"sitemapindex": "sitemap", "urlset": "url"}.get(local(root.tag))
        if wanted is None:
            return []
        urls = (child_text(el, "loc") for el in root if local(el.tag) == wanted)
        return [url for url in urls if url]

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        return []
