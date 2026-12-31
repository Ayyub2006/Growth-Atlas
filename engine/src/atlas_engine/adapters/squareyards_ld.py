"""Square Yards listing pages: schema.org Apartment items -> canonical listing cards with a labelled area basis.

Price and the carpet/built-up areas are stated only in the item description ("Asking Price: 61,00,000",
"Approx. Carpet Area: 569"), so they are read from there; contacts and free text are never kept.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.adapters.base import ParsedSnapshot, Record, expect_kinds, make_record
from atlas_engine.config import SourceConfig

MAX_BODY = 3_000_000
ITEM_TYPES = {"Apartment", "House", "Residence", "SingleFamilyResidence", "RealEstateListing"}
PRICE = re.compile(r"Asking Price:\s*([\d,]{4,15})")
CARPET = re.compile(r"Carpet Area:\s*([\d,]{2,8}(?:\.\d+)?)")
BUILT_UP = re.compile(r"Built-?up Area:\s*([\d,]{2,8}(?:\.\d+)?)")


def _is_listing(item: dict) -> bool:
    kinds = item.get("@type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    return any(isinstance(kind, str) and kind in ITEM_TYPES for kind in kinds)


def _scalar(value: object) -> str | None:
    """Only plain strings and numbers are kept; objects and lists in odd places are dropped."""
    return (
        str(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else None
    )


def _number(text: str) -> str:
    return text.replace(",", "")


SLUG_AREA = re.compile(r"-(\d+(?:\.\d+)?)-(sq-ft|sq-yd|sq-yards?|sq-m|sqm)(?=-|/|$)", re.IGNORECASE)
UNIT_TEXT = {
    "sq-ft": "sqft",
    "sq-yd": "sq yd",
    "sq-yard": "sq yd",
    "sq-yards": "sq yd",
    "sq-m": "sq m",
    "sqm": "sq m",
}


def _unit_from_slug(floor: str, link: str | None) -> tuple[str, str | None]:
    """The floor size is written in the seller's unit, which the link slug names ("-160-sq-yd-villa"); when the slug carries the
    same number the slug's unit is used, otherwise the old sqft default stays."""
    match = SLUG_AREA.search(link or "")
    try:
        same = match is not None and float(match.group(1)) == float(floor)
    except ValueError:
        same = False
    if not same:
        return "sqft", None
    unit = match.group(2).lower()
    return UNIT_TEXT[unit], "sq-yd" if "yd" in unit or "yard" in unit else unit


def _fields(item: dict) -> dict:
    description = str(item.get("description") or "")[:2000]
    address = item.get("address") if isinstance(item.get("address"), dict) else {}
    fields: dict = {"title": _scalar(item.get("name")), "link": _scalar(item.get("url"))}
    if price := PRICE.search(description):
        fields["price"] = f"₹ {_number(price.group(1))}"
    for basis, pattern in (("carpet", CARPET), ("built_up", BUILT_UP)):
        if match := pattern.search(description):
            fields.update(area=f"{_number(match.group(1))} sqft", area_basis=basis)
            break
    else:
        if floor := _scalar(item.get("floorSize")):
            unit, slug_unit = _unit_from_slug(floor, fields.get("link"))
            fields.update(area=f"{floor} {unit}", area_basis="unlabelled")
            if slug_unit:
                fields["area_slug_unit"] = slug_unit
    if rooms := _scalar(item.get("numberOfRooms")):
        fields["bhk"] = f"{rooms} BHK"
    if locality := address.get("streetAddress") or address.get("addressLocality"):
        fields["locality"] = str(locality)
    return {k: v for k, v in fields.items() if v}


LISTING_ID = re.compile(r"/(\d{5,})/?$")
RENT_PRICE = re.compile(
    r"₹\s*[\d,]+(?:\.\d+)?(?:\s*(?:Lacs?|Lakhs?|Crores?|Cr|K|L)\b)?", re.IGNORECASE
)


def _card_prices(tree: LexborHTMLParser) -> dict[str, str]:
    """Rent pages state the rent only in the visible card ("₹ 75,000 / Per Month"), keyed by the card's listing id.
    Only the price element is read: agent names and buttons in the card are never touched."""
    prices: dict[str, str] = {}
    for card in tree.css("article[propertyid]"):
        node = card.css_first('[class*="price"]')
        found = RENT_PRICE.search(node.text()) if node else None
        if found:
            prices[card.attributes.get("propertyid", "")] = re.sub(
                r"\s+", " ", found.group(0)
            ).strip()
    return prices


UNIT_BHK = re.compile(r"(\d+(?:\.\d)?)\s*BHK", re.IGNORECASE)
MAX_PROJECTS = 200


def _project_units(tree: LexborHTMLParser) -> Iterable[dict]:
    """New-project cards: one developer-quoted price and area per unit type, under the project's name and locality."""
    for card in tree.css("article.project-card")[:MAX_PROJECTS]:
        link = card.css_first("a[href]")
        name = link.text(strip=True) if link else ""
        heading = card.css_first("h2")
        after = heading.text(strip=True).split(name, 1)[-1] if heading and name else ""
        locality = after.split(",")[0].strip() or None
        for unit in card.css(".unit-card"):
            title, price, area = (
                unit.css_first(".unit-title"),
                unit.css_first(".unit-price"),
                unit.css_first("[data-area]"),
            )
            if not (title and price):
                continue
            bhk = UNIT_BHK.search(title.text())
            fields = {
                "title": f"{name} - {title.text(strip=True)}" if name else title.text(strip=True),
                "price": price.text(strip=True),
                "area": f"{area.attributes.get('data-area')} sqft"
                if area and area.attributes.get("data-area")
                else None,
                "area_basis": "unit_listed",
                "bhk": f"{bhk.group(1)} BHK" if bhk else None,
                "locality": locality,
                "link": link.attributes.get("href") if link else None,
                "_source": "project_unit",
            }
            yield {k: v for k, v in fields.items() if v}


TILE_ID = re.compile(r"dse-tile-(\d+)-title")
TILE_RERA = re.compile(
    r"RERA:\s*(PR/GJ/(?:[^/\n]{1,60}/){3}[A-Z]{2,4}\d{3,8}(?:/[A-Z0-9]{1,12}){0,4})"
)
TILE_POSSESSION = re.compile(r"Possession\s+((?:[A-Za-z]{3,9}\s+)?\d{4})")
TILE_STATUS = re.compile(r"\b(Ready to Move|Under Construction)\b")
TILE_LINK = re.compile(r"(?:-npd-\d+|/\d+/project)$")
TILE_UNITS = re.compile(r"Number of Units\s+(\d+)")
MAX_TILES = 100


def _clean(node) -> str:
    return re.sub(r"\s+", " ", node.text(separator=" ")).strip() if node is not None else ""


def _tile_configs(card) -> list[tuple[str, str, str]]:
    """(bhk, price, area) per configuration row; empty when the three lists do not line up, so nothing is mis-paired."""
    kinds, prices, areas = (
        [_clean(n) for n in card.css(".config-type")],
        [_clean(n) for n in card.css(".config-price")],
        [_clean(n) for n in card.css(".avail-area")],
    )
    return (
        list(zip(kinds, prices, areas, strict=True))
        if len(kinds) == len(prices) == len(areas)
        else []
    )


def _dse_tiles(tree: LexborHTMLParser, base_url: str) -> Iterable[dict]:
    """New-project tiles: one record per configuration (BHK, price, area), each carrying the project's id, possession, units and RERA number.
    Only named elements are read; lead buttons, gallery text and amenity tags are never touched."""
    for card in tree.css("article.dse-tile")[:MAX_TILES]:
        name = _clean(card.css_first(".project-name"))
        if not name:
            continue
        found = TILE_ID.search(card.attributes.get("aria-labelledby", ""))
        link = next(
            (
                a.attributes["href"].removesuffix("/floor-plans")
                for a in card.css("a[href]")
                if TILE_LINK.search(a.attributes["href"].removesuffix("/floor-plans"))
            ),
            None,
        )
        text = _clean(card)
        starting = _clean(card.css_first(".price-value"))
        facts = {
            "project_id": found.group(1) if found else None,
            "project_name": name,
            "locality": _clean(card.css_first(".location-name")).split(",")[0].strip() or None,
            "link": urljoin(base_url, link) if link else None,
            "possession": (m.group(1) if (m := TILE_POSSESSION.search(text)) else None),
            "status": (m.group(1) if (m := TILE_STATUS.search(text)) else None),
            "units_total": (m.group(1) if (m := TILE_UNITS.search(text)) else None),
            "starting_price": starting if "₹" in starting else None,
            "rera": (re.sub(r"\s+", " ", m.group(1)).strip()[:120] if (m := TILE_RERA.search(text)) else None),
            "listing_kind": "new_project",
        }  # fmt: skip
        configs = _tile_configs(card)
        if not configs:
            yield {
                k: v for k, v in {"title": name, "price": starting or None, **facts}.items() if v
            }
        for kind, price, area in configs:
            square_feet = re.search(r"([\d,]+(?:\.\d+)?)", area)
            fields = {
                "title": f"{name} - {kind}" if kind else name,
                "price": price,
                "area": f"{square_feet.group(1).replace(',', '')} sqft" if square_feet else None,
                "area_basis": "unit_listed" if square_feet else None,
                "bhk": kind or None,
                **facts,
            }
            yield {k: v for k, v in fields.items() if v}


class SquareYardsAdapter:
    name = "squareyards_ld"
    version = "8"  # 8: price-on-request text kept in price; 7: rent prices keep a bare L (lakh) unit; 5: new-project tiles (one record per configuration); 4: rent price from the card by listing id; 3: area unit from the link slug

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        expect_kinds(snap, {"html"})
        if len(snap.body) > MAX_BODY:
            return []
        node = LexborHTMLParser(snap.body.decode("utf-8", errors="replace")).css_first(
            'link[rel="next"]'
        )
        href = node.attributes.get("href") if node else None
        return [urljoin(snap.url, href)] if href else []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        expect_kinds(snap, {"html"})
        if len(snap.body) > MAX_BODY:
            return []
        tree = LexborHTMLParser(snap.body.decode("utf-8", errors="replace"))
        records = []
        prices = _card_prices(tree)
        for node in tree.css('script[type="application/ld+json"]'):
            try:
                item = json.loads(node.text())
            except ValueError:
                continue
            if isinstance(item, dict) and _is_listing(item):
                fields = _fields(item)
                found = LISTING_ID.search(fields.get("link") or "")
                if "price" not in fields and found and found.group(1) in prices:
                    fields["price"] = prices[found.group(1)]
                records.append(make_record(self, snap, "listing_card", fields))
        records.extend(make_record(self, snap, "listing_card", f) for f in _project_units(tree))
        records.extend(
            make_record(self, snap, "listing_card", f) for f in _dse_tiles(tree, snap.url)
        )
        return records
