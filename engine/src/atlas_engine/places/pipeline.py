"""Gathering area names from stored data and wiring listings to places. Helpers here are pure; the database steps live in the scripts."""

from __future__ import annotations

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

NOT_A_CITY = {"gift-city"}  # GIFT City is an area, never a city


def city_id(slug: str | None) -> str | None:
    return f"gj/{slug}" if slug and slug not in NOT_A_CITY else None


def _cities_alt(cities: Sequence[str]) -> str:
    return "|".join(
        re.escape(c) for c in sorted(cities, key=len, reverse=True) if c not in NOT_A_CITY
    )


def split_locality(text: str | None, cities: Sequence[str]) -> tuple[str, str | None]:
    """'Sargasan, Gandhinagar' -> ('Sargasan', 'gj/gandhinagar'); a bare city -> ('', city); no city -> (text, None)."""
    raw = (text or "").strip()
    if not raw:
        return "", None
    head, _, last = raw.rpartition(",")
    if (
        head and last.strip().lower() == "gujarat"
    ):  # a trailing state name never hides the city before it
        raw = head.strip()
    area, _, last = raw.rpartition(",")
    candidate = last.strip().lower().replace(" ", "-")
    if area and candidate in cities and candidate not in NOT_A_CITY:
        return area.strip(), city_id(candidate)
    if raw.lower().replace(" ", "-") in cities and raw.lower().replace(" ", "-") not in NOT_A_CITY:
        return "", city_id(raw.lower().replace(" ", "-"))
    return raw, None


def houssed_area(url: str, cities: Sequence[str]) -> tuple[str, str] | None:
    """Houssed files an area as its own first path segment: /gandhinagar-adalaj/sale/flats."""
    first = urlsplit(url).path.strip("/").split("/")[0]
    match = re.fullmatch(rf"({_cities_alt(cities)})-([a-z0-9-]+)", first)
    return (city_id(match.group(1)), match.group(2)) if match else None


def sy_area(url: str, cities: Sequence[str]) -> tuple[str, str] | None:
    """Square Yards rate pages: /property-rates/<area>-<city>; GIFT City appears under both Ahmedabad and Gandhinagar."""
    match = re.fullmatch(
        rf"/property-rates/([a-z0-9-]+?)-({_cities_alt(cities)})", urlsplit(url).path
    )
    if (
        not match
        or match.group(1) in {"ahmedabad", "gandhinagar"}
        or match.group(1) in cities
        and match.group(1) not in NOT_A_CITY
    ):
        return None
    return city_id(match.group(2)), match.group(1)


def mb_area(url: str, cities: Sequence[str]) -> tuple[str, str] | None:
    """MagicBricks locality trend pages: .../Multistorey-Apartment-rates-Zundal-in-Gandhinagar (last path segment only)."""
    segment = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    match = re.fullmatch(
        rf"[A-Za-z-]+?-rates-(.+)-in-({_cities_alt(cities)})", segment, re.IGNORECASE
    )
    if not match or match.group(1).upper() == "ALL-RESIDENTIAL":
        return None
    return city_id(match.group(2).lower()), match.group(1).replace("-", " ")


def rera_city(rera: str | None, cities: Sequence[str]) -> str | None:
    """The city a RERA number names: its taluka when that is one of our cities (Sanand, Dholera), else its district (PR/GJ/<district>/<taluka>/...)."""
    parts = [p.strip().lower().replace(" ", "-") for p in (rera or "").split("/")]
    if len(parts) < 4 or parts[0] != "pr" or parts[1] != "gj":
        return None
    for candidate in (parts[3], parts[2]):
        if candidate in cities and candidate not in NOT_A_CITY:
            return city_id(candidate)
    return None
