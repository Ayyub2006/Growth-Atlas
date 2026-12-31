"""RERA registration number parser. Per-state patterns live in config/rera/states.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from atlas_engine.formats.values.common import EXPLICIT, LIKELY, clip, digits_to_ascii

STATES_FILE = Path(__file__).resolve().parents[4] / "config" / "rera" / "states.yaml"
MIN_YEAR, FUTURE_YEARS = 2016, 15
AMENDMENT = re.compile(r"^A\d+[A-Z]?$")
EXTENSION = re.compile(r"^EX\d+$")
DATE6 = re.compile(r"^\d{6}$")


@dataclass(frozen=True)
class ReraNumber:
    raw: str
    ok: bool
    state_code: str | None = None
    kind: str | None = None
    district: str | None = None
    taluka: str | None = None
    authority: str | None = None
    serial: str | None = None
    amendments: tuple[str, ...] = ()
    extensions: tuple[str, ...] = ()
    registered_on: date | None = None
    extended_to: date | None = None
    confidence: float = 0.0
    notes: tuple[str, ...] = ()


@lru_cache(maxsize=4)
def _states(path: str) -> tuple[dict, ...]:
    entries = yaml.safe_load(Path(path).read_text())["states"]
    return tuple(
        {**e, "match": re.compile(e["match"]), "serial": re.compile(f"^{e['serial']}$")}
        for e in entries
    )


def _date(token: str, today: date) -> date | None:
    day, month, year = int(token[:2]), int(token[2:4]), 2000 + int(token[4:])
    if not MIN_YEAR <= year <= today.year + FUTURE_YEARS:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_rera(
    value: object, today: date | None = None, states_file: Path = STATES_FILE
) -> ReraNumber:
    try:
        return _parse(value, today or date.today(), states_file)
    except Exception:  # noqa: BLE001 - a normaliser must never raise
        return ReraNumber(str(value)[:64], False, notes=("unexpected_error",))


def _parse(value: object, today: date, states_file: Path) -> ReraNumber:
    raw, notes = clip(value)
    text = re.sub(r"\s*/\s*", "/", digits_to_ascii(raw).strip().upper())
    for state in _states(str(states_file)):
        if state["match"].search(text):
            return _from_state(raw, text, state, today, notes)
    return ReraNumber(raw, False, notes=("unknown_state_format", *notes))


def _from_state(
    raw: str, text: str, state: dict, today: date, notes: tuple[str, ...]
) -> ReraNumber:
    segments = text.split("/")
    index = next((i for i, s in enumerate(segments) if state["serial"].match(s)), None)
    if index is None:
        return ReraNumber(raw, False, state["state_code"], notes=("no_serial", *notes))
    head = dict(zip(state["fields"], segments[:index], strict=False))
    amendments, extensions, dates, flags = [], [], [], list(notes)
    for token in segments[index + 1 :]:
        if AMENDMENT.match(token):
            amendments.append(token)
        elif EXTENSION.match(token):
            extensions.append(token)
        elif DATE6.match(token):
            dates.append(_date(token, today))
        else:
            flags.append(f"unknown_tail:{token}")
    if dates and None in dates:
        flags.append("date_out_of_range")
    return ReraNumber(
        raw=raw,
        ok=True,
        state_code=state["state_code"],
        kind=head.get("kind"),
        district=head.get("district"),
        taluka=head.get("taluka"),
        authority=head.get("authority"),
        serial=segments[index],
        amendments=tuple(amendments),
        extensions=tuple(extensions),
        registered_on=dates[0] if dates else None,
        extended_to=dates[-1] if len(dates) > 1 else None,
        confidence=EXPLICIT if not flags else LIKELY,
        notes=tuple(flags),
    )
