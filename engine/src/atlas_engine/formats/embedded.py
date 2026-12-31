"""Structured data hiding inside HTML pages: JSON-LD, __NEXT_DATA__, window state, Open Graph.

Own bounded extraction (no extruct/rdflib). Strict JSON only: embedded blocks are machine
generated, so a block that does not parse is skipped, never "repaired" into something else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.formats.jsonlike import parse_json

MAX_SCRIPT_CHARS = 2_000_000
MAX_ITEMS = 50
STATE_START = re.compile(r"(?:window\.)?(__NUXT__|__INITIAL_STATE__)\s*=\s*\{")
STATE_KINDS = {"__NUXT__": "nuxt-data", "__INITIAL_STATE__": "initial-state"}


@dataclass(frozen=True)
class Embedded:
    kind: str
    value: Any
    notes: tuple[str, ...] = ()


def extract_embedded(html: str) -> list[Embedded]:
    try:
        return _extract(html)[:MAX_ITEMS]
    except Exception:  # noqa: BLE001 - hostile markup must never raise
        return []


def _extract(html: str) -> list[Embedded]:
    tree = LexborHTMLParser(html)
    found: list[Embedded] = []
    for node in tree.css('script[type="application/ld+json"]'):
        found.extend(_json_ld(node.text()))
    next_data = tree.css_first("script#__NEXT_DATA__")
    if next_data is not None:
        found.extend(_strict("next-data", next_data.text()))
    for node in tree.css("script:not([type]), script[type='text/javascript']"):
        found.extend(_window_state(node.text()))
    meta = {
        n.attributes["property"]: n.attributes.get("content", "")
        for n in tree.css('meta[property^="og:"]')
        if n.attributes.get("property")
    }
    if meta:
        found.append(Embedded("opengraph", meta))
    return found


def _strict(kind: str, text: str) -> list[Embedded]:
    if not text or len(text) > MAX_SCRIPT_CHARS:
        return []
    parsed = parse_json(text, repair=False)
    return [Embedded(kind, parsed.value, parsed.notes)] if parsed.value is not None else []


def _json_ld(text: str) -> list[Embedded]:
    if not text or len(text) > MAX_SCRIPT_CHARS:
        return []
    parsed = parse_json(text, repair=False)
    value = parsed.value
    if isinstance(value, dict) and isinstance(value.get("@graph"), list):
        value = value["@graph"]
    items = value if isinstance(value, list) else [value]
    return [Embedded("json-ld", item, parsed.notes) for item in items if isinstance(item, dict)]


def _window_state(text: str) -> list[Embedded]:
    if not text or len(text) > MAX_SCRIPT_CHARS:
        return []
    found = []
    for match in STATE_START.finditer(text):
        body = _balanced_object(text, match.end() - 1)
        if body:
            found.extend(_strict(STATE_KINDS[match.group(1)], body))
    return found


def _balanced_object(text: str, start: int) -> str | None:
    depth = 0
    in_string = escaped = False
    for index in range(start, min(len(text), start + MAX_SCRIPT_CHARS)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None
