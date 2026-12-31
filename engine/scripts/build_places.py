"""Build the place registry: curated places + the Ahmedabad gazetteer + areas discovered from stored data -> database.

  build_places.py [--dry-run]

Writes config/places/discovered.yaml (reviewable, committed) and saves places, aliases and links to the database.
Reads DATABASE_URL. Discovery inputs: listing localities (with the city the source files them under), Houssed sitemap area pages,
MagicBricks locality trend pages and Square Yards rate pages already stored by fetch-doc.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter
from pathlib import Path

import psycopg
import yaml

from atlas_engine.formats.values.locality import normalize_text
from atlas_engine.listing_export import GUJARAT_CITIES, city_from_url
from atlas_engine.places.discover import Observation, discover
from atlas_engine.places.pipeline import (
    city_id,
    houssed_area,
    mb_area,
    rera_city,
    split_locality,
    sy_area,
)
from atlas_engine.places.resolver import Alias, Place
from atlas_engine.places.seed import adjacency_links, dump_places, load_places, merge_gazetteer

ENGINE = Path(__file__).resolve().parent.parent
CURATED = ENGINE / "config" / "places" / "curated.yaml"
GAZETTEER = ENGINE / "config" / "gazetteer" / "ahmedabad.yaml"
DISCOVERED = ENGINE / "config" / "places" / "discovered.yaml"
CITIES = GUJARAT_CITIES


def gazetteer_places() -> tuple[list[Place], list[Alias]]:
    document = yaml.safe_load(GAZETTEER.read_text(encoding="utf-8"))
    places, aliases = [], []
    for item in document["localities"]:
        place_id = f"gj/ahmedabad/{item['key'].replace('_', '-')}"
        places.append(Place(place_id, item["name"], "area", "gj/ahmedabad"))
        aliases += [Alias(a, place_id) for a in (item["name"], *item.get("aliases", ()))]
    return places, aliases


def observations(conn) -> list[Observation]:
    found: list[Observation] = []
    for source, url, locality in conn.execute(
        "SELECT source_id, url, coalesce(raw->>'locality', '') FROM listing_latest"
    ):
        area, claimed = split_locality(locality, CITIES)
        city = claimed or city_id(city_from_url(url))
        if area and city:
            found.append(Observation(city, area, source))
    for rera, locality in conn.execute(
        "SELECT raw->>'rera', coalesce(raw->>'locality', '') FROM listing_latest WHERE raw->>'rera' IS NOT NULL"
    ):
        area, _ = split_locality(locality, CITIES)
        if area and (city := rera_city(rera, CITIES)):
            found.append(
                Observation(city, area, "rera", weight=10)
            )  # the registration number names the real city; still needs two sightings to create a place
    for (path,) in conn.execute(
        "SELECT path FROM document WHERE source = 'houssed_probe' AND url LIKE '%sale-popular-sitemap%'"
    ):
        for loc in re.findall(r"<loc>([^<]+)</loc>", Path(path).read_text(errors="ignore")):
            if hit := houssed_area(loc, CITIES):
                found.append(
                    Observation(hit[0], hit[1].replace("-", " "), "houssed", strong=True, weight=5)
                )
    for (url,) in conn.execute(
        "SELECT url FROM document WHERE source = 'magicbricks_rates' AND status = 200"
    ):
        if hit := mb_area(url, CITIES):
            found.append(Observation(hit[0], hit[1], "magicbricks_rates", strong=True, weight=5))
    for (path,) in conn.execute(
        "SELECT path FROM document WHERE source = 'squareyards_rates' AND status = 200"
    ):
        for href in set(
            re.findall(
                r"https://www\.squareyards\.com/property-rates/[a-z0-9-]+",
                Path(path).read_text(errors="ignore"),
            )
        ):
            if hit := sy_area(href, CITIES):
                found.append(
                    Observation(hit[0], hit[1].replace("-", " "), "squareyards_rates", strong=True)
                )
    return [o for o in found if o.city_id]


def main() -> None:
    seed = load_places([CURATED])
    g_places, g_aliases = merge_gazetteer(seed.places, seed.aliases, *gazetteer_places())
    city_ids = [p.id for p in seed.places if p.kind == "city"]
    known = {(c, normalize_text(a.alias)) for a in [*seed.aliases, *g_aliases] for c in city_ids}
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        obs = observations(conn)
    city_names = {normalize_text(p.name) for p in seed.places if p.kind in ("city", "state")} | {
        "gift city"
    }
    found = discover(obs, adjacent=seed.adjacent, city_names=city_names, known=known, min_count=2)
    counts = Counter(o.source for o in obs)
    print(f"observations {len(obs)} {dict(counts)}")
    print(
        f"discovered places {len(found.places)}, links {len(found.links)}, review items {len(found.review)}"
    )
    for item in found.review[:12]:
        print("  review:", item.kind, item.name, item.cities)
    if "--dry-run" in sys.argv:
        return
    DISCOVERED.write_text(
        "# Written by scripts/build_places.py from stored data. Review; fix names and parents by editing curated.yaml.\n"
        + dump_places(found.places, found.aliases, found.links),
        encoding="utf-8",
    )
    import asyncio

    from atlas_engine.db import create_pool
    from atlas_engine.places.store import rebuild_places

    async def save() -> None:
        pool = await create_pool(os.environ["DATABASE_URL"])
        try:  # the registry is derived from files and stored data: replaced whole, in one transaction
            await rebuild_places(
                pool,
                [
                    {
                        "places": seed.places,
                        "aliases": seed.aliases,
                        "links": [*seed.links, *adjacency_links(seed.adjacent)],
                        "origin": "curated",
                        "verified": True,
                    },
                    {
                        "places": g_places,
                        "aliases": g_aliases,
                        "links": [],
                        "origin": "gazetteer",
                        "verified": False,
                    },
                    {
                        "places": found.places,
                        "aliases": found.aliases,
                        "links": found.links,
                        "origin": "discovered",
                        "verified": False,
                    },
                ],
            )
        finally:
            await pool.close()

    asyncio.run(save())
    print("saved")


if __name__ == "__main__":
    main()
