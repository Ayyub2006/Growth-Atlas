"""Resolve raw area text to a place in the hierarchy (state > district > city > area).

Pure and total: it never raises and never guesses. Exact and contained alias matches only; fuzzy near misses are the review report's job.
See docs/PLACES.md for the rules (most specific place wins, the source's city claim is kept, same-name places are split by city).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from atlas_engine.formats.values.locality import normalize_text

MAX_TEXT = 256
KIND_DEPTH = {"state": 0, "district": 1, "city": 2, "area": 3}
CITY_ONLY_SCORE = 60.0
EXACT_SCORE = 100.0
CONTAINED_SCORE = 90.0


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    kind: str
    parent_id: str | None


@dataclass(frozen=True)
class Alias:
    alias: str
    place_id: str
    scope_id: str | None = None  # the alias applies only under this place (a city)


@dataclass(frozen=True)
class Link:
    place_id: str
    related_id: str
    relation: str  # "listed_under": the place is commonly filed under related_id


@dataclass(frozen=True)
class Resolution:
    place_id: str | None
    method: str  # exact | contained | city_only | none
    score: float
    candidates: tuple[str, ...] = ()
    ambiguous: bool = False
    claimed_ids: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


NONE = Resolution(None, "none", 0.0)


class PlaceIndex:
    def __init__(
        self, places: Sequence[Place], aliases: Sequence[Alias], links: Sequence[Link] = ()
    ):
        self._places = {p.id: p for p in places}
        self._aliases: dict[str, list[Alias]] = {}
        for alias in aliases:
            self._aliases.setdefault(normalize_text(alias.alias), []).append(alias)
        self._longest_first = sorted(self._aliases, key=len, reverse=True)
        self._expected: dict[str, set[str]] = {}
        self._adjacent: dict[str, set[str]] = {}
        for link in links:
            if link.relation == "listed_under":
                self._expected.setdefault(link.place_id, set()).add(link.related_id)
            elif link.relation == "adjacent":
                self._adjacent.setdefault(link.place_id, set()).add(link.related_id)
                self._adjacent.setdefault(link.related_id, set()).add(link.place_id)

    def ancestors(self, place_id: str) -> list[str]:
        chain, seen = [], {place_id}
        parent = self._places[place_id].parent_id if place_id in self._places else None
        while parent and parent not in seen and parent in self._places:
            chain.append(parent)
            seen.add(parent)
            parent = self._places[parent].parent_id
        return chain

    def roll_up(self, resolution: Resolution) -> list[tuple[str, str]]:
        if not resolution.place_id:
            return []
        rows = [(resolution.place_id, "canonical")]
        rows += [(a, "ancestor") for a in self.ancestors(resolution.place_id)]
        rows += [(c, "claimed") for c in resolution.claimed_ids if c not in {r[0] for r in rows}]
        return rows

    def resolve(self, texts: Sequence[object], city_hint: str | None = None) -> Resolution:
        try:
            return self._resolve(texts, city_hint)
        except Exception:  # noqa: BLE001 - a normaliser must never raise
            return Resolution(None, "none", 0.0, notes=("unexpected_error",))

    def _depth(self, place_id: str) -> int:
        return KIND_DEPTH.get(self._places[place_id].kind, 0)

    def _candidates(self, normal: str, city_hint: str | None) -> list[str]:
        """Places an alias names, narrowed by scope and then by the hinted city's chain when several remain."""
        entries = [a for a in self._aliases.get(normal, ()) if a.place_id in self._places]
        scoped = [
            a.place_id
            for a in entries
            if a.scope_id is None
            or not city_hint  # no city known: every scoped place stays a candidate, so the name is reported ambiguous, not unmatched
            or a.scope_id == city_hint
            or a.scope_id in self._hint_chain(city_hint)
        ]
        ids = list(dict.fromkeys(scoped))
        if len(ids) > 1 and city_hint:
            inside = [p for p in ids if city_hint == p or city_hint in self.ancestors(p)]
            ids = inside or ids
        return ids

    def _fit(self, place_id: str, hint: str | None) -> int:
        """2: the place lies inside the hinted city (or no city is known); 1: the city is adjacent or an expected alternate filing; 0: unrelated."""
        if not hint or hint in {place_id, *self.ancestors(place_id)}:
            return 2
        home = self._city_of(place_id)
        expected = hint in self._expected.get(place_id, set())
        return 1 if expected or (home and hint in self._adjacent.get(home, set())) else 0

    def _hint_chain(self, city_hint: str | None) -> set[str]:
        return {city_hint, *self.ancestors(city_hint)} if city_hint in self._places else set()

    def _resolve(self, texts: Sequence[object], city_hint: str | None) -> Resolution:
        hint = city_hint if city_hint in self._places else None
        found: list[tuple[tuple[int, int, int, int], str, str, float]] = []
        ambiguous: list[str] = []
        for index, text in enumerate(texts):
            raw = (text if isinstance(text, str) else "")[:MAX_TEXT]
            normal = normalize_text(raw)
            if not normal:
                continue
            hits = [(normal, "exact", EXACT_SCORE)] if normal in self._aliases else []
            if not hits:
                padded = f" {normal} "
                hits = [
                    (a, "contained", CONTAINED_SCORE)
                    for a in self._longest_first
                    if f" {a} " in padded
                ]
            for alias, method, score in hits:
                ids = self._candidates(alias, hint)
                if len(ids) > 1:
                    ambiguous = ids
                elif ids:
                    # prefer a place that fits the source's city, then the earlier (structured) text, then the more specific place
                    fit = self._fit(ids[0], hint)
                    rank = (min(fit, 1), -index, fit, self._depth(ids[0]), len(alias))
                    found.append((rank, ids[0], method, score))
        best = max(found)[1:] if found else None
        if ambiguous and (
            best is None or self._places[best[0]].kind != "area"
        ):  # an unresolved area is never replaced by a city
            return Resolution(
                None,
                "none",
                0.0,
                candidates=tuple(sorted(ambiguous)),
                ambiguous=True,
                notes=("ambiguous",),
            )
        if best is None:
            return (
                Resolution(hint, "city_only", CITY_ONLY_SCORE, notes=("no_area_match",))
                if hint
                else NONE
            )
        place_id, method, score = best
        return self._with_claim(place_id, method, score, hint)

    def _city_of(self, place_id: str) -> str | None:
        for candidate in (place_id, *self.ancestors(place_id)):
            if self._places[candidate].kind == "city":
                return candidate
        return None

    def _with_claim(self, place_id: str, method: str, score: float, hint: str | None) -> Resolution:
        chain = {place_id, *self.ancestors(place_id)}
        if not hint or hint in chain:
            return Resolution(place_id, method, score)
        if self._places[place_id].kind in (
            "state",
            "district",
        ):  # text naming a wider place than any city: the source's city is the answer
            return Resolution(hint, "city_only", CITY_ONLY_SCORE, notes=("text_names_wider_place",))
        if self._places[place_id].kind == "city" and place_id in self.ancestors(hint):
            return Resolution(hint, "city_only", CITY_ONLY_SCORE, notes=("text_names_parent_city",))
        expected = hint in self._expected.get(place_id, set())
        home = self._city_of(place_id)
        if (
            self._places[place_id].kind == "area"
            and not expected
            and home
            and self._places[hint].kind == "city"
            and hint not in self._adjacent.get(home, set())
        ):
            return Resolution(
                hint,
                "city_only",
                CITY_ONLY_SCORE,
                candidates=(place_id,),
                notes=("same_name_other_city",),
            )
        note = "listed_under_expected" if expected else "parent_mismatch"
        return Resolution(place_id, method, score, claimed_ids=(hint,), notes=(note,))
