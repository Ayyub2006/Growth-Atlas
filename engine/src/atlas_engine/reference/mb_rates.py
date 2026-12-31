"""MagicBricks rates pages: the city page lists locality cards (range, average, quarter-on-quarter change) with a "View trends" link;
each locality page embeds a quarter series (average, low, high rates per sq ft) and the current rates of four property types."""

from __future__ import annotations

import json
import re

from selectolax.lexbor import LexborHTMLParser

CARD = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9 .,'&/()-]{1,45}?)₹([\d,]+)-([\d,]+) /sqftAVERAGE ₹/SQFT₹([\d,]+)([+-]?\d+(?:\.\d+)?)%Q-o-Q"
)
PERIOD = re.compile(r"((?:Jan-Mar|Apr-Jun|Jul-Sep|Oct-Dec) \d{4})")
TREND_PATH = re.compile(r"/Property-Rates-Trends/[A-Za-z-]+-rates-.+-in-[A-Za-z-]+$")
SERIES_KEYS = ("quarterValues", "averageRangeValues", "lowerRangeValues", "upperRangeValues")


def _int(text: str) -> int:
    return int(text.replace(",", ""))


def _pct(text: str | None) -> float | None:
    match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*%\s*", text or "")
    return float(match.group(1)) if match else None


def _balanced(text: str, start: int) -> str | None:
    depth = 0
    for index in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return text[start : index + 1]
    return None


def parse_city_page(html: str) -> list[dict]:
    tree = LexborHTMLParser(html)
    body = re.sub(r"\s+", " ", tree.body.text(separator="") if tree.body else "")
    cards = CARD.findall(body)
    links = [
        a.attributes.get("href", "")
        for a in tree.css("a[href]")
        if a.text(strip=True) == "View trends" and TREND_PATH.search(a.attributes.get("href", ""))
    ]
    if len(cards) != len(links):
        raise ValueError(f"{len(cards)} locality cards but {len(links)} trend links")
    period = PERIOD.search(body)
    heading = tree.css_first("h1")
    city = (
        re.sub(r"^Property Rates in\s+", "", re.sub(r"\s+", " ", heading.text()).strip())
        if heading
        else ""
    )
    return [
        {"city": city, "locality": re.sub(r"^.*?Compare Locality Prices|^.*?View trends", "", name).strip(), "low": _int(low), "high": _int(high),
         "avg": _int(avg), "qoq_pct": float(change), "period": period.group(1) if period else "", "trend_url": link}
        for (name, low, high, avg, change), link in zip(cards, links, strict=True)
    ]  # fmt: skip


def parse_locality_page(html: str) -> dict:
    series: list[dict] = []
    first = html.find('"quarterValues"')
    if first >= 0:
        window = html[first : first + 3000]
        arrays = {}
        for key in SERIES_KEYS:
            found = re.search(rf'"{key}":(\[[^\]]*\])', window)
            if found:
                arrays[key] = json.loads(found.group(1))
        quarters = arrays.get("quarterValues", [])
        if quarters and all(len(arrays.get(k, [])) == len(quarters) for k in SERIES_KEYS[1:]):
            series = [{"quarter": q, "avg": a, "low": lo, "high": hi} for q, a, lo, hi in zip(quarters, arrays["averageRangeValues"], arrays["lowerRangeValues"], arrays["upperRangeValues"], strict=True)]  # fmt: skip
    types: list[dict] = []
    start = html.find('"tabsData"')
    blob = _balanced(html, html.find("{", start)) if start >= 0 else None
    if blob:
        try:
            tabs = json.loads(blob)
        except ValueError:
            tabs = {}
        for entries in tabs.values():
            for entry in entries if isinstance(entries, list) else []:
                data = entry.get("comparativeData") or {}
                if entry.get("desc") and data.get("avg"):
                    types.append({"property_type": entry["desc"], "avg": _int(data["avg"]), "qoq_pct": _pct(data.get("avgqoq")), "low": _int(data["minprice"]) if data.get("minprice") else None,
                                  "high": _int(data["maxprice"]) if data.get("maxprice") else None, "low_qoq_pct": _pct(data.get("minqoq")), "high_qoq_pct": _pct(data.get("maxqoq"))})  # fmt: skip
    return {"series": series, "types": types}
