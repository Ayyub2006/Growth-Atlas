"""Vocabulary mapper: source labels to canonical values. Unmapped input is flagged, never dropped."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from atlas_engine.formats.values.common import EXPLICIT, LIKELY, clip


def _fold(text: str) -> str:
    """Casefold, strip punctuation and collapse spaces; unicode letters and digits survive."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", text)).strip()


@dataclass(frozen=True)
class VocabValue:
    raw: str
    canonical: str | None
    confidence: float
    notes: tuple[str, ...]
    ok: bool


@dataclass(frozen=True)
class Vocab:
    exact: dict[str, str]
    folded: dict[str, str]

    @classmethod
    def from_mapping(cls, mapping: dict[str, list[str]]) -> Vocab:
        exact: dict[str, str] = {}
        folded: dict[str, str] = {}
        for canonical, aliases in mapping.items():
            for alias in [canonical, *aliases]:
                key = _fold(alias)
                if folded.get(key, canonical) != canonical:
                    raise ValueError(
                        f"alias {alias!r} maps to both {folded[key]!r} and {canonical!r}"
                    )
                folded[key] = canonical
                exact[alias] = canonical
        return cls(exact, folded)


def load_vocab(path: Path, name: str) -> Vocab:
    return Vocab.from_mapping(yaml.safe_load(Path(path).read_text())[name])


def map_vocab(value: object, vocab: Vocab) -> VocabValue:
    raw, notes = clip(value)
    if not raw.strip():
        return VocabValue(raw, None, 0.0, ("blank", *notes), False)
    if raw in vocab.exact:
        return VocabValue(raw, vocab.exact[raw], EXPLICIT, notes, True)
    canonical = vocab.folded.get(_fold(raw))
    if canonical is None:
        return VocabValue(raw, None, 0.0, ("unmapped", *notes), False)
    return VocabValue(raw, canonical, LIKELY, notes, True)
