"""Project name normalisation: `norm` (server contract), `key` (grouping only) and an explicit `phase`.

`key` is a grouping aid, never an identity: two projects with the same key in the same district can still be
different projects. Group on (district, key), never on key alone.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from atlas_engine.formats.values.common import clip, digits_to_ascii

LEGAL_SUFFIXES = {"pvt", "ltd", "llp", "limited", "private"}
ROMAN = {
    "i": "1",
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
}
PHASE_WORD = re.compile(r"\b(?:phase|tower|block|wing|part)\s+([a-z]|\d{1,2}|[ivx]{1,4})$")
DASH_PHASE = re.compile(r"\s-\s*(\d{1,2})$")


@dataclass(frozen=True)
class NameKey:
    raw: str
    norm: str
    key: str
    phase: str | None
    notes: tuple[str, ...]
    ok: bool


def _keep(text: str, sep: str) -> str:
    """Keep letters, combining marks and digits of any script; everything else becomes `sep`."""
    return "".join(c if unicodedata.category(c)[0] in "LMN" else sep for c in text)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", digits_to_ascii(text)).casefold()


def parse_name(value: object) -> NameKey:
    try:
        return _parse(value)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return NameKey(str(value)[:64], "", "", None, ("unexpected_error",), False)


def _parse(value: object) -> NameKey:
    raw, notes = clip(value)
    folded = _fold(raw).strip()
    norm = _keep(folded, "").replace(" ", "")
    phase = None
    dash = DASH_PHASE.search(folded)
    if dash:
        phase, folded = dash.group(1), folded[: dash.start()]
    spaced = re.sub(r"\s+", " ", _keep(folded, " ")).strip()
    before_phase = spaced
    word = PHASE_WORD.search(spaced)
    if word and phase is None:
        phase = ROMAN.get(word.group(1), word.group(1))
        spaced = spaced[: word.start()].strip()
    tokens = spaced.split()
    while tokens and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    key = " ".join(tokens)
    if phase and not key:
        key = before_phase
    return NameKey(raw, norm, key, phase, notes, bool(key))
