"""Place seed files (YAML): curated by hand or written by discovery. One format for both, validated on load."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from atlas_engine.formats.values.locality import normalize_text
from atlas_engine.places.resolver import Alias, Link, Place

KINDS = {"state", "district", "city", "area"}


class SeedError(ValueError):
    """A seed file that would corrupt the registry: refused whole, never half-loaded."""


@dataclass
class Seed:
    places: list[Place] = field(default_factory=list)
    aliases: list[Alias] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    adjacent: list[set[str]] = field(default_factory=list)


def _alias(entry: object, place_id: str) -> Alias:
    if isinstance(entry, dict):
        return Alias(str(entry["alias"]), place_id, entry.get("scope"))
    return Alias(str(entry), place_id)


def load_places(paths: Sequence[Path]) -> Seed:
    seed = Seed()
    ids: set[str] = set()
    for path in paths:
        document = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        for item in document.get("places", []):
            if item.get("kind") not in KINDS:
                raise SeedError(f"{item.get('id')}: unknown kind {item.get('kind')!r}")
            if item["id"] in ids:
                raise SeedError(f"duplicate place id {item['id']}")
            ids.add(item["id"])
            seed.places.append(Place(item["id"], item["name"], item["kind"], item.get("parent")))
            seed.aliases += [_alias(a, item["id"]) for a in item.get("aliases", [])]
            seed.links += [
                Link(item["id"], related, "listed_under")
                for related in item.get("listed_under", [])
            ]
        for group in document.get("adjacent_cities", []):
            seed.adjacent.append({g if "/" in g else f"gj/{g}" for g in group})
    missing = [p.id for p in seed.places if p.parent_id and p.parent_id not in ids]
    if missing:
        raise SeedError(f"unknown parent for {missing[:5]}")
    unknown_links = [link for link in seed.links if link.related_id not in ids]
    if unknown_links:
        raise SeedError(f"listed_under points at unknown places: {unknown_links[:3]}")
    owners: dict[tuple[str, str], str] = {}
    for alias in seed.aliases:
        slot = (normalize_text(alias.alias), alias.scope_id or "")
        if owners.setdefault(slot, alias.place_id) != alias.place_id:
            raise SeedError(
                f"alias {alias.alias!r} (scope {alias.scope_id or 'any'}) names both {owners[slot]} and {alias.place_id}"
            )
    return seed


def dump_places(places: Sequence[Place], aliases: Sequence[Alias], links: Sequence[Link]) -> str:
    entries = []
    for place in places:
        entry: dict = {"id": place.id, "name": place.name, "kind": place.kind}
        if place.parent_id:
            entry["parent"] = place.parent_id
        mine = [a for a in aliases if a.place_id == place.id]
        if mine:
            entry["aliases"] = [
                a.alias if not a.scope_id else {"alias": a.alias, "scope": a.scope_id} for a in mine
            ]
        under = [link.related_id for link in links if link.place_id == place.id]
        if under:
            entry["listed_under"] = under
        entries.append(entry)
    return yaml.safe_dump({"places": entries}, allow_unicode=True, sort_keys=False, width=120)


def adjacency_links(groups: Sequence[set[str]]) -> list[Link]:
    """Two-way `adjacent` links between every pair of cities in each group (cities that share border areas)."""
    links = []
    for group in groups:
        for one in sorted(group):
            links += [Link(one, other, "adjacent") for other in sorted(group - {one})]
    return links


def merge_gazetteer(
    curated_places: Sequence[Place],
    curated_aliases: Sequence[Alias],
    g_places: Sequence[Place],
    g_aliases: Sequence[Alias],
) -> tuple[list[Place], list[Alias]]:
    """Curated places win: a gazetteer entry sharing a spelling with a curated place is dropped and its spellings move to the curated place."""
    owner = {normalize_text(a.alias): a.place_id for a in curated_aliases}
    absorbed = {
        a.place_id: owner[normalize_text(a.alias)]
        for a in g_aliases
        if normalize_text(a.alias) in owner
    }
    places = [p for p in g_places if p.id not in absorbed]
    aliases = [Alias(a.alias, absorbed.get(a.place_id, a.place_id), a.scope_id) for a in g_aliases]
    return places, aliases
