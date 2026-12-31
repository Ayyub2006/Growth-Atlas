"""Geography resolver: district, taluka and PIN signals to canonical ids, with conflicts flagged.

Reference data is YAML per state (config/geo/*.yaml). Source-derived lists are marked unverified.
District name, source district code and the district inside the RERA number are resolved independently;
disagreement is flagged, never silently averaged away.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml
from rapidfuzz import fuzz, process

from atlas_engine.formats.values.common import clip, digits_to_ascii

FUZZY_CUTOFF = 90
PIN = re.compile(r"^[1-9][0-9]{5}$")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", digits_to_ascii(text)).casefold()
    return re.sub(
        r"\s+", " ", "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    ).strip()


@dataclass(frozen=True)
class GeoMatch:
    state_code: str | None
    district_id: str | None
    taluka_id: str | None
    pin: str | None
    confidence: float
    notes: tuple[str, ...]
    ok: bool
    country: str = "IN"
    city_id: str | None = None


@dataclass(frozen=True)
class StateGeo:
    code: str
    pin_prefixes: tuple[str, ...]
    aliases: dict[str, frozenset[str]]  # folded alias -> district ids
    talukas: dict[str, dict[str, str]]  # district id -> folded taluka -> taluka id
    cities: dict[str, dict[str, str]]  # district id -> folded city alias -> city id


def load_geo(paths: list[Path]) -> dict[str, StateGeo]:
    states: dict[str, StateGeo] = {}
    for path in paths:
        doc = yaml.safe_load(Path(path).read_text())
        aliases: dict[str, set[str]] = defaultdict(set)
        talukas: dict[str, dict[str, str]] = {}
        cities: dict[str, dict[str, str]] = {}
        for district in doc["districts"]:
            for alias in [district["name"], *district.get("aliases", [])]:
                aliases[_fold(alias)].add(district["id"])
            talukas[district["id"]] = {
                _fold(t["name"]): t["id"] for t in district.get("talukas", [])
            }
            cities[district["id"]] = {
                _fold(alias): c["id"]
                for c in district.get("cities", [])
                for alias in [c["name"], *c.get("aliases", [])]
            }
        states[doc["state_code"]] = StateGeo(
            doc["state_code"],
            tuple(doc.get("pin_prefixes", ())),
            {k: frozenset(v) for k, v in aliases.items()},
            talukas,
            cities,
        )
    return states


def _candidates(state: StateGeo, text: object) -> frozenset[str]:
    raw, _ = clip(text)
    key = _fold(raw)
    if not key:
        return frozenset()
    if key in state.aliases:
        return state.aliases[key]
    hit = process.extractOne(key, list(state.aliases), scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
    return state.aliases[hit[0]] if hit else frozenset()


def resolve_geo(
    geo: dict[str, StateGeo],
    state_code: str,
    *,
    district: object = None,
    dist_code: object = None,
    rera_district: object = None,
    taluka: object = None,
    city: object = None,
    pin: object = None,
) -> GeoMatch:
    state = geo.get(state_code)
    if state is None:
        return GeoMatch(None, None, None, None, 0.0, ("state:unknown",), False)
    notes: list[str] = []
    by_name = _candidates(state, district)
    by_code = _candidates(state, dist_code)
    by_rera = _candidates(state, rera_district)
    district_id = _settle(by_name, by_code, by_rera, notes)
    if district_id is None:
        return GeoMatch(state_code, None, None, None, 0.0, ("district:unmapped", *notes), False)
    taluka_id = _taluka(state, district_id, taluka, notes)
    city_id = _city(state, district_id, city, notes)
    pin_value = _pin(state, pin, notes)
    confidence = 1.0 if not notes else 0.9
    return GeoMatch(
        state_code, district_id, taluka_id, pin_value, confidence, tuple(notes), True, "IN", city_id
    )


def _settle(by_name, by_code, by_rera, notes: list[str]) -> str | None:
    signals = {"name": by_name, "code": by_code, "rera": by_rera}
    named = {label: ids for label, ids in signals.items() if ids}
    if not named:
        return None
    primary_label = next(label for label in ("name", "rera", "code") if label in named)
    primary = named[primary_label]
    chosen = next(iter(primary)) if len(primary) == 1 else None
    if chosen is None:
        for label, ids in named.items():  # ambiguous primary: another signal may settle it
            overlap = primary & ids
            if label != primary_label and len(overlap) == 1:
                chosen = next(iter(overlap))
        if chosen is None:
            notes.append("district:ambiguous")
            return None
    for label, ids in named.items():
        if label != primary_label and chosen not in ids:
            notes.append(f"geo:conflict({primary_label}|{label})")
    return chosen


def _taluka(state: StateGeo, district_id: str, taluka: object, notes: list[str]) -> str | None:
    raw, _ = clip(taluka)
    key = _fold(raw)
    if not key:
        return None
    known = state.talukas.get(district_id, {})
    if key in known:
        return known[key]
    hit = (
        process.extractOne(key, list(known), scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
        if known
        else None
    )
    if hit:
        return known[hit[0]]
    notes.append("taluka:unknown")
    return None


def _city(state: StateGeo, district_id: str, city: object, notes: list[str]) -> str | None:
    key = _fold(clip(city)[0])
    if not key:
        return None
    known = state.cities.get(district_id, {})
    if key in known:
        return known[key]
    hit = (
        process.extractOne(key, list(known), scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
        if known
        else None
    )
    if hit:
        return known[hit[0]]
    notes.append("city:unknown")
    return None


def _pin(state: StateGeo, pin: object, notes: list[str]) -> str | None:
    raw, _ = clip(pin)
    text = digits_to_ascii(raw).strip()
    if not text:
        notes.append("pin:blank")
        return None
    if not PIN.match(text):
        notes.append("pin:invalid")
        return None
    if state.pin_prefixes and not text.startswith(state.pin_prefixes):
        notes.append("pin:prefix_mismatch")
    return text
