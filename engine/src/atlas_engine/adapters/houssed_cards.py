"""Houssed listing pages: one `article.app-card` per project, with labelled values (BHK, Property Type, Carpet Area, Possession)
and a price range. Contact buttons, images and free text are never kept. Pages are numbered with `?page=N`, ten cards a page,
and the page states its total ("907 properties"), so the next page is derived from the number and the total.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds, make_record
from atlas_engine.config import SourceConfig

MAX_BODY = 3_000_000
MAX_CARDS = 50
PER_PAGE = 10
MAX_TOTAL = 50_000  # five thousand pages: more than any one Gujarat city lists
TOTAL = re.compile(r"(\d[\d,]*)\s+propert", re.IGNORECASE)
LABELS = {"bhk": "bhk", "property type": "property_type", "possession": "possession"}
AREA_LABELS = {
    "carpet area": "carpet",
    "super built-up": "super_built_up",
    "built-up area": "built_up",
    "area": "unlabelled",
}
PRICE = re.compile(r"₹")


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.text()).strip() if node is not None else ""


def _card_fields(card, base_url: str) -> dict:
    fields: dict = {}
    if heading := card.css_first("h2"):
        fields["title"] = _text(heading)
    if place := card.css_first("span.truncate"):
        fields["locality"] = _text(place)
    for label in card.css("p"):
        text = _text(label).lower()
        key = LABELS.get(text) or ("area" if text in AREA_LABELS else None)
        value = label.next
        while key and value is not None and not _text(value):
            value = value.next
        if key and value is not None and value.tag == "p":
            fields[key] = _text(value)
            if key == "area":
                fields["area_basis"] = AREA_LABELS[text]
    if price := next(
        (p for p in card.css("p") if PRICE.search(_text(p)) and len(_text(p)) < 60), None
    ):
        fields["price"] = _text(price)
    for anchor in card.css(
        "a[href]"
    ):  # the project page: a relative or same-site http(s) link, never a chat or phone link
        absolute = urljoin(base_url, anchor.attributes.get("href", ""))
        if (
            urlsplit(absolute).scheme in ("http", "https")
            and urlsplit(absolute).netloc == urlsplit(base_url).netloc
        ):
            fields["link"] = absolute
            break
    return {k: v for k, v in fields.items() if v}


def _page_number(url: str) -> int:
    values = parse_qs(urlsplit(url).query).get("page", ["1"])
    return int(values[0]) if values[0].isdigit() else 1


def _with_page(url: str, number: int) -> str:
    parts = urlsplit(url)
    pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "page"]
    return urlunsplit(parts._replace(query=urlencode([*pairs, ("page", str(number))])))


class HoussedAdapter:
    name = "houssed_cards"
    version = "2"  # 2: same-site http links only, repeated query parameters kept, page total = largest count capped

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def _tree(self, snap: ParsedSnapshot) -> LexborHTMLParser | None:
        expect_kinds(snap, {"html"})
        if len(snap.body) > MAX_BODY:
            return None
        return LexborHTMLParser(snap.body.decode("utf-8", errors="replace"))

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        tree = self._tree(snap)
        if tree is None or not tree.css("article.app-card"):
            return []
        counts = [int(n.replace(",", "")) for n in TOTAL.findall(_text(tree.body))]
        total = min(
            max(counts, default=0), MAX_TOTAL
        )  # a stray small count never ends the chain; an absurd one is capped
        number = _page_number(snap.url)
        return [_with_page(snap.url, number + 1)] if number * PER_PAGE < total else []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        tree = self._tree(snap)
        if tree is None:
            return []
        return [
            make_record(self, snap, "listing_card", fields)
            for card in tree.css("article.app-card")[:MAX_CARDS]
            if (fields := _card_fields(card, snap.url))
        ]
