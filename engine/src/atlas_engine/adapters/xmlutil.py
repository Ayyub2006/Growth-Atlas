"""Safe XML parsing for untrusted feeds and sitemaps (no entities, no network)."""

from __future__ import annotations

from lxml import etree

PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)


def parse_xml(body: bytes):
    try:
        return etree.fromstring(body, PARSER)
    except etree.XMLSyntaxError:
        return None


def local(tag) -> str:
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def child_text(element, name: str) -> str | None:
    for child in element:
        if local(child.tag) == name and (child.text or "").strip():
            return child.text.strip()
    return None
