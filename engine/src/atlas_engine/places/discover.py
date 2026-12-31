"""Turn the area names sources use into places (docs/PLACES.md).

Each observation is (the city the source filed it under, the area name as written, the source). The same name filed under two
adjacent cities (Ahmedabad and Gandhinagar share border areas) is ONE place with a `listed_under` link; the same name in cities that
are far apart is two places with city-scoped aliases. Nothing is merged by fuzzy similarity.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from atlas_engine.formats.values.locality import normalize_text
from atlas_engine.places.resolver import Alias, Link, Place

MIN_NAME = 3
ADDRESS = re.compile(
    r"^(behind|beside|near|nr|opp|opposite|b/s|bh|plot|block|survey|r\.?\s?s\.?\s?no|tp|fp|c/o|shop|office|flat|house)\b|,|\b(tp|fp|rs)[\s.-]*\d|\bno\.?\s*\d",
    re.IGNORECASE,
)
GENERIC = frozenset(
    {
        "sector",
        "road",
        "society",
        "area",
        "city",
        "nagar",
        "colony",
        "circle",
        "highway",
        "main road",
        "other",
        "others",
    }
)


@dataclass(frozen=True)
class Observation:
    city_id: str
    raw_name: str
    source: str
    strong: bool = False  # from a site's own area page (URL structure), not free listing text
    weight: int = 1  # how much this sighting counts when choosing the parent city (an authority such as a RERA number counts more)


@dataclass(frozen=True)
class ReviewItem:
    kind: str  # border_area | same_name_far_cities
    name: str
    cities: tuple[str, ...]


def looks_like_address(text: str) -> bool:
    """Free-text addresses ("Behind Old Narol Court, Narol", "Block No 476") are never areas; the resolver still finds the real area inside them."""
    return bool(ADDRESS.search(text.strip()))


@dataclass
class Discovery:
    places: list[Place] = field(default_factory=list)
    aliases: list[Alias] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    review: list[ReviewItem] = field(default_factory=list)
    sources: dict[str, list[str]] = field(default_factory=dict)


def _components(cities: set[str], adjacent: Sequence[set[str]]) -> list[set[str]]:
    """Cities that touch through an adjacency group form one component."""
    parts: list[set[str]] = []
    for city in sorted(cities):
        joined = [p for p in parts if any(city in group and p & group for group in adjacent)]
        merged = {city}.union(*joined) if joined else {city}
        parts = [p for p in parts if p not in joined] + [merged]
    return sorted(parts, key=lambda p: sorted(p))


def discover(
    observations: Iterable[Observation],
    *,
    adjacent: Sequence[set[str]] = (),
    city_names: set[str] = frozenset(),  # type: ignore[assignment]
    known: set[tuple[str, str]] = frozenset(),  # type: ignore[assignment]
    min_count: int = 1,
) -> Discovery:
    spellings: dict[str, Counter] = defaultdict(Counter)  # folded name -> written form counts
    by_city: dict[str, Counter] = defaultdict(Counter)  # folded name -> city -> sightings
    seen_in: dict[tuple[str, str], set[str]] = defaultdict(set)
    strong: set[str] = set()
    sightings: Counter = Counter()
    for item in observations:
        key = normalize_text(item.raw_name)
        if (
            len(key) < MIN_NAME
            or key in GENERIC
            or key in city_names
            or (item.city_id, key) in known
            or looks_like_address(item.raw_name)
        ):
            continue
        if item.strong:
            strong.add(key)
        spellings[key][item.raw_name.strip()] += 1
        by_city[key][item.city_id] += item.weight
        sightings[key] += 1
        seen_in[(key, item.city_id)].add(item.source)
    result = Discovery()
    for key in sorted(by_city):
        if key not in strong and sightings[key] < min_count:
            continue
        cities = set(by_city[key])
        components = _components(cities, adjacent)
        display = max(
            spellings[key].items(),
            key=lambda kv: (kv[1], kv[0] == kv[0].title() or kv[0].isupper(), kv[0]),
        )[0]
        display = display if any(c.isupper() for c in display) else key.title()
        for part in components:
            primary = max(sorted(part), key=lambda c: by_city[key][c])
            slug = key.replace(" ", "-")
            place_id = f"{primary}/{slug}"
            result.places.append(Place(place_id, display, "area", primary))
            scoped = len(components) > 1
            result.aliases.append(Alias(key, place_id, primary if scoped else None))
            result.sources[place_id] = sorted({s for c in part for s in seen_in[(key, c)]})
            for other in sorted(part - {primary}):
                result.links.append(Link(place_id, other, "listed_under"))
            if len(part) > 1:
                result.review.append(ReviewItem("border_area", key, tuple(sorted(part))))
        if len(components) > 1:
            result.review.append(ReviewItem("same_name_far_cities", key, tuple(sorted(cities))))
    return result
