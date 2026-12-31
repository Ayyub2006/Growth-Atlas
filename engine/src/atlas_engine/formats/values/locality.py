"""Locality matching against a curated gazetteer (English, Gujarati, Hindi aliases).

Never merges on score alone: an exact or contained alias wins; a fuzzy match is accepted only
when it is clearly better than every other locality; ties are reported as ambiguous.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from rapidfuzz import fuzz, process

MAX_INPUT = 256
FUZZY_CUTOFF = 90.0
FUZZY_MARGIN = 3.0
MIN_FUZZY_LENGTH = 4
PUNCTUATION = re.compile(r"[.\-_,/()'\"|:;\u2010-\u2015\u2212]")
JOINERS = str.maketrans("", "", "\u200c\u200d")

Method = Literal["exact", "contained", "fuzzy", "none"]


def normalize_text(text: str) -> str:
    folded = unicodedata.normalize("NFC", text).translate(JOINERS).casefold()
    return " ".join(PUNCTUATION.sub(" ", folded).split())


@dataclass(frozen=True)
class Locality:
    key: str
    name: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class LocalityMatch:
    raw: str
    key: str | None
    score: float
    alias: str | None = None
    method: Method = "none"
    ambiguous: bool = False
    candidates: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


class Gazetteer:
    def __init__(self, entries: list[Locality], index: dict[str, str]):
        self.entries = entries
        self.index = index
        self._by_length = sorted(index, key=len, reverse=True)

    @classmethod
    def from_entries(cls, entries: list[Locality]) -> Gazetteer:
        index: dict[str, str] = {}
        for entry in entries:
            for alias in (entry.name, *entry.aliases):
                normal = normalize_text(alias)
                if normal and index.setdefault(normal, entry.key) != entry.key:
                    raise ValueError(
                        f"alias conflict: {alias!r} maps to {index[normal]} and {entry.key}"
                    )
        return cls(entries, index)

    @property
    def aliases_longest_first(self) -> list[str]:
        return self._by_length


def load_gazetteer(path: Path) -> Gazetteer:
    document = yaml.safe_load(Path(path).read_text())
    entries = [
        Locality(item["key"], item["name"], tuple(item.get("aliases", ())))
        for item in document["localities"]
    ]
    keys = [e.key for e in entries]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate locality key in gazetteer")
    return Gazetteer.from_entries(entries)


def parse_locality(text: object, gazetteer: Gazetteer) -> LocalityMatch:
    try:
        return _match(text, gazetteer)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return LocalityMatch(str(text)[:64], None, 0.0, notes=("unexpected_error",))


def _match(text: object, gazetteer: Gazetteer) -> LocalityMatch:
    raw = (text if isinstance(text, str) else str(text or ""))[:MAX_INPUT]
    normal = normalize_text(raw)
    if not normal:
        return LocalityMatch(raw, None, 0.0, notes=("empty",))
    if normal in gazetteer.index:
        return LocalityMatch(raw, gazetteer.index[normal], 100.0, normal, "exact")
    return (
        _contained(raw, normal, gazetteer)
        or _fuzzy(raw, normal, gazetteer)
        or LocalityMatch(raw, None, 0.0)
    )


def _contained(raw: str, normal: str, gazetteer: Gazetteer) -> LocalityMatch | None:
    padded = f" {normal} "
    hits = [a for a in gazetteer.aliases_longest_first if f" {a} " in padded]
    if not hits:
        return None
    longest = len(hits[0])
    best = [a for a in hits if len(a) == longest]
    keys = sorted({gazetteer.index[a] for a in best})
    if len(keys) > 1:
        return LocalityMatch(
            raw,
            None,
            0.0,
            method="contained",
            ambiguous=True,
            candidates=tuple(keys),
            notes=("ambiguous",),
        )
    return LocalityMatch(raw, keys[0], 100.0, best[0], "contained")


def _fuzzy(raw: str, normal: str, gazetteer: Gazetteer) -> LocalityMatch | None:
    if len(normal) < MIN_FUZZY_LENGTH:
        return None
    hits = process.extract(
        normal,
        gazetteer.aliases_longest_first,
        scorer=fuzz.ratio,
        limit=8,
        score_cutoff=FUZZY_CUTOFF,
    )
    best_by_key: dict[str, tuple[float, str]] = {}
    for alias, score, _ in hits:
        key = gazetteer.index[alias]
        if key not in best_by_key or score > best_by_key[key][0]:
            best_by_key[key] = (score, alias)
    if not best_by_key:
        return None
    ranked = sorted(best_by_key.items(), key=lambda item: item[1][0], reverse=True)
    top_key, (top_score, top_alias) = ranked[0]
    if len(ranked) > 1 and top_score - ranked[1][1][0] < FUZZY_MARGIN:
        return LocalityMatch(
            raw,
            None,
            top_score,
            method="fuzzy",
            ambiguous=True,
            candidates=tuple(sorted(key for key, _ in ranked[:2])),
            notes=("ambiguous",),
        )
    return LocalityMatch(raw, top_key, float(top_score), top_alias, "fuzzy")
