"""Config-driven listing pages. Selectors come from the source YAML and may be ordered fallback lists;
when the card selector stops matching entirely, schema.org JSON-LD on the page is used instead.

The winning selector index is recorded in `_selector_index`, so a quiet shift to a fallback is a
drift signal rather than a silent change.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds, make_record
from atlas_engine.config import SourceConfig
from atlas_engine.formats.embedded import extract_embedded

SAFE_SCHEMES = ("http://", "https://")
LISTING_TYPES = {
    "RealEstateListing",
    "Residence",
    "Apartment",
    "House",
    "SingleFamilyResidence",
    "Accommodation",
}


def _extract_one(node, spec: str) -> str | None:
    selector, _, attribute = spec.partition("@")
    target = node.css_first(selector)
    if target is None:
        return None
    value = target.attributes.get(attribute) if attribute else target.text(strip=True)
    return value.strip() if value and value.strip() else None


def _extract(node, spec: str | list[str]) -> tuple[str | None, int | None]:
    """First selector that yields text wins. Returns (value, winning index for list specs)."""
    specs = [spec] if isinstance(spec, str) else list(spec)
    for index, one in enumerate(specs):
        value = _extract_one(node, one)
        if value:
            return value, (index if not isinstance(spec, str) else None)
    return None, None


def _trim(value: str, pattern: str | None) -> str | None:
    """Keep only the part a field's `field_trim` regex captures (all groups joined); a value that does not match is dropped."""
    if not pattern:
        return value
    match = re.search(pattern, value)
    return "".join(g for g in match.groups() if g) if match else None


def _card_fields(card, spec: dict[str, Any], trim: dict[str, str] | None = None) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    winners: dict[str, int] = {}
    for name, selector in spec.items():
        value, index = _extract(card, selector)
        value = _trim(value, (trim or {}).get(name)) if value else value
        if value:
            fields[name] = value
            if index is not None:
                winners[name] = index
    if winners:
        fields["_selector_index"] = winners
    return fields


def _as_text(value: Any) -> str | None:
    return None if value in (None, "") else str(value)


def _first(value: Any) -> Any:
    return value[0] if isinstance(value, list) and value else value


def _ld_fields(item: dict) -> dict[str, Any]:
    offer = _first(item.get("offers")) or {}
    address = item.get("address")
    locality = (
        address.get("addressLocality") or address.get("streetAddress")
        if isinstance(address, dict)
        else address
    )
    size = item.get("floorSize") or {}
    price = _as_text(offer.get("price") if isinstance(offer, dict) else None)
    currency = offer.get("priceCurrency") if isinstance(offer, dict) else None
    bedrooms = _as_text(item.get("numberOfBedrooms") or item.get("numberOfRooms"))
    area = (
        f"{size.get('value')} {size.get('unitText', '')}".strip()
        if isinstance(size, dict) and size.get("value")
        else None
    )
    fields = {
        "title": _as_text(item.get("name")),
        "price": (f"₹ {price}" if currency == "INR" else price),
        "locality": _as_text(locality),
        "area": area,
        "bhk": f"{bedrooms} BHK" if bedrooms else None,
        "link": _as_text(item.get("url")),
    }
    return {k: v for k, v in fields.items() if v}


MEASURABLE = {"price", "area", "bhk"}


def _fallback_index(fields: dict, options: dict) -> dict[str, int]:
    """Mark each spec'd field as coming from one past its last selector: drift then sees the shift."""
    spec = options["fields"]
    return {
        name: (1 if isinstance(spec[name], str) else len(spec[name]))
        for name in fields
        if name in spec
    }


def _numbered_pages(url: str, html: str, spec: dict | None) -> list[str]:
    """Pages 2..N for a first listing page, from the total the page embeds; numbered pages never paginate again.

    spec: pattern ("{base}/page-{n}"), total_regex (one group), per_page, max_pages.
    """
    if not spec:
        return []
    tail = re.escape(spec["pattern"].split("{base}", 1)[-1]).replace(re.escape("{n}"), r"\d+")
    match = re.search(spec["total_regex"], html)
    current = re.search(tail + "$", url)
    if (current and not spec.get("chain")) or not match:
        return []
    try:
        total = int(match.group(1).replace(",", ""))
        pages = min(-(-total // spec["per_page"]), spec.get("max_pages", 50))
    except (ValueError, ZeroDivisionError):
        return []
    if spec.get("chain"):  # one step at a time, so a "no new listings" page can end the chain
        here = int(re.search(r"(\d+)$", current.group(0)).group(1)) if current else 1
        return (
            [spec["pattern"].format(base=re.sub(tail + "$", "", url).rstrip("/"), n=here + 1)]
            if here < pages
            else []
        )
    return [spec["pattern"].format(base=url.rstrip("/"), n=n) for n in range(2, pages + 1)]


def _count_ok(html: str, spec: dict | None) -> bool:
    """With `require_count`, a page counts only when it states a positive result count (a zero-result page falls back to unrelated cards)."""
    if not spec:
        return True
    match = re.search(spec["regex"], html)
    try:
        return bool(match) and int(match.group(1).replace(",", "")) > 0
    except ValueError:
        return False


def _is_listing(item: dict) -> bool:
    kinds = item.get("@type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    return any(k in LISTING_TYPES for k in kinds)


class HtmlListingAdapter:
    name = "html_listing"
    version = "3"  # 3: locality and area-basis fields for MagicBricks

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        expect_kinds(snap, {"html"})
        options = src.options
        html = snap.body.decode("utf-8", errors="replace")
        if not _count_ok(html, options.get("require_count")):
            return []
        tree = LexborHTMLParser(html)
        records = []
        for card in tree.css(options["item"]):
            fields = _card_fields(card, options["fields"], options.get("field_trim"))
            if fields:
                records.append(make_record(self, snap, "listing_card", fields))
        if records or not options.get("embedded_fallback", True):
            return records
        return self._embedded(snap, html, options)

    def _embedded(self, snap: ParsedSnapshot, html: str, options: dict) -> list[Record]:
        records = []
        for embedded in extract_embedded(html):
            if (
                embedded.kind == "json-ld"
                and isinstance(embedded.value, dict)
                and _is_listing(embedded.value)
            ):
                fields = _ld_fields(embedded.value)
                if MEASURABLE & fields.keys():
                    fields.update(
                        _source="json-ld", _selector_index=_fallback_index(fields, options)
                    )
                    records.append(make_record(self, snap, "listing_card", fields))
        return records

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        expect_kinds(snap, {"html"})
        options = src.options
        html = snap.body.decode("utf-8", errors="replace")
        tree = LexborHTMLParser(html)
        found: list[str | None] = []
        if options.get("next"):
            found.append(_extract(tree.root, options["next"])[0])
        link_spec = options["fields"].get("link")
        if link_spec and options.get("follow_cards", True):
            found.extend(_extract(card, link_spec)[0] for card in tree.css(options["item"]))
        found.extend(_numbered_pages(snap.url, html, options.get("paginate")))
        absolute = (urljoin(snap.url, link) for link in found if link)
        return list(dict.fromkeys(u for u in absolute if u.startswith(SAFE_SCHEMES)))
