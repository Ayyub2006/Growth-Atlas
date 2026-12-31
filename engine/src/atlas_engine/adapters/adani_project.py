"""Adani Realty project pages -> one developer-quoted record per Gujarat project page. Facts only; no page copy or images."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from selectolax.lexbor import LexborHTMLParser

from atlas_engine.adapters.base import ParsedSnapshot, Record, make_record
from atlas_engine.adapters.sitemap import SitemapAdapter
from atlas_engine.config import SourceConfig

MAX_BODY = 2_000_000
PRICE = re.compile(r"Price starting\s*@\s*([\d.,]+)\s*(Cr|Crore|Lacs?|Lakhs?|L)\b", re.IGNORECASE)
RERA = re.compile(r"RERA No\.?\s*(PR/[A-Z]{2}/[^|]{0,200}?(?:/\d{6}){1,2})")
GUJRERA_LINK = re.compile(r"www\.gujrera\.gujarat\.gov\.in")
ON_REQUEST = re.compile(r"Price Available on Request", re.IGNORECASE)
CONFIG = re.compile(r"Configuration\s*\.\.\.\s*(.{1,300}?)\s+More\b")
POSSESSION = re.compile(r"Possession Date\s*\.\.\.\s*(\d{2})-(\d{2})-(\d{4})")
UNIT_SIZE = re.compile(r"Unit Size[^.]{0,80}\.\.\.\s*(.{1,300}?)\s+More\b")
UNIT_MULTIPLIER = {"cr": Decimal(10**7), "crore": Decimal(10**7)}
LAKH = Decimal(10**5)
MAX_FIELD = 300


def _price(number: str, unit: str) -> Decimal | None:
    try:
        value = Decimal(number.replace(",", ""))
    except ArithmeticError:
        return None
    return value * UNIT_MULTIPLIER.get(unit.lower(), LAKH)


def _possession(text: str) -> str | None:
    match = POSSESSION.search(text)
    if not match:
        return None
    day, month, year = match.groups()
    try:
        return datetime(int(year), int(month), int(day)).date().isoformat()
    except ValueError:
        return None


def _clip(value: str | None) -> str | None:
    return value[:MAX_FIELD].strip() if value else None


class AdaniProjectAdapter:
    name = "adani_project"
    version = "1"

    def seeds(self, src: SourceConfig) -> Iterable[str]:
        return list(src.seeds)

    def discover(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[str]:
        return SitemapAdapter().discover(snap, src) if snap.kind in ("sitemap", "xml") else []

    def parse(self, snap: ParsedSnapshot, src: SourceConfig | None = None) -> Iterable[Record]:
        if snap.kind in ("sitemap", "xml") or len(snap.body) > MAX_BODY:
            return []
        tree = LexborHTMLParser(snap.body.decode("utf-8", errors="replace"))
        text = re.sub(r"\s+", " ", tree.body.text(separator=" ") if tree.body else "")
        price = PRICE.search(text)
        rera = RERA.search(text)
        marker = price or ON_REQUEST.search(text) or (GUJRERA_LINK.search(text) if rera else None)
        if not marker:
            return []  # not a project page: nothing to record
        h1 = tree.css_first("h1")
        name = _clip(h1.text().strip() if h1 else None)
        head = text[: marker.start()].rstrip(" \u2022|")[-160:]
        place = head.rsplit(name, 1)[-1].strip() if name and name in head else head.strip()
        locality, sep, city = (part.strip() for part in place.rpartition(","))
        locality, city = (
            (locality, city) if sep else (city, "")
        )  # no comma: the place is the locality
        config = CONFIG.search(text)
        size = UNIT_SIZE.search(text)
        fields = {
            "name": name,
            "locality": _clip(locality or None),
            "city": _clip(city or None),
            "price_from_inr": _price(price.group(1), price.group(2)) if price else None,
            "price_basis": "developer_quoted",
            "rera_no": _clip(rera.group(1)) if rera else None,
            "configuration": _clip(config.group(1)) if config else None,
            "possession_date": _possession(text),
            "unit_size_text": _clip(size.group(1)) if size else None,
        }
        return [make_record(self, snap, "developer_project", fields)]
