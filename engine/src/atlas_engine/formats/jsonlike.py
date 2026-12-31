"""Lenient JSON in tiers: strict, tolerant (NaN, bigints), NDJSON, then repair with a no-invention check.

Never raises. Repaired output is always flagged: a number that came out of a repair is never
trusted as money without validation (the projection layer enforces that).
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Literal

import json_repair
import orjson

MAX_DEPTH = 100
MAX_REPAIR_CHARS = 262_144
# orjson turns integers beyond 64 bits into floats (silent precision loss); stdlib keeps them exact.
BIGINT = re.compile(r"(?<![\d.eE])\d{19,}(?![\d.eE])")

Method = Literal["orjson", "stdlib", "ndjson", "repair", "none"]


@dataclass(frozen=True)
class Parsed:
    value: Any | None
    method: Method
    notes: tuple[str, ...] = ()
    error: str | None = None


def _failed(error: str, *notes: str) -> Parsed:
    return Parsed(None, "none", notes, error)


def max_depth(text: str) -> int:
    """Linear bracket-depth scan that ignores string contents. Runs before any parser."""
    depth = deepest = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif char in "]}":
            depth = max(0, depth - 1)
    return deepest


def parse_json(text: str, *, repair: bool = True) -> Parsed:
    try:
        return _parse(text, repair)
    except Exception:  # noqa: BLE001 - parsing hostile text must never raise
        return _failed("unexpected_error")


def _parse(text: str, repair: bool) -> Parsed:
    stripped = text.strip()
    if not stripped:
        return _failed("empty")
    if max_depth(stripped) > MAX_DEPTH:
        return _failed("depth_exceeded")
    strict = _strict(stripped)
    if strict:
        return strict
    lines = _ndjson(stripped)
    if lines:
        return lines
    if not repair:
        return _failed("unparseable")
    return _repair(stripped)


def _strict(text: str) -> Parsed | None:
    bigint = bool(BIGINT.search(text))
    if not bigint:
        try:
            return Parsed(orjson.loads(text), "orjson")
        except orjson.JSONDecodeError:
            pass
    constants: list[str] = []

    def note_constant(name: str) -> None:
        constants.append(name)

    try:
        value = json.loads(text, parse_constant=note_constant)
    except (ValueError, RecursionError):
        return None
    notes = (*(("nonfinite_to_null",) if constants else ()), *(("bigint_exact",) if bigint else ()))
    return Parsed(_null_nonfinite(value) if constants else value, "stdlib", notes)


def _null_nonfinite(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _null_nonfinite(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_null_nonfinite(v) for v in value]
    return value


def _ndjson(text: str) -> Parsed | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    good: list[Any] = []
    for line in lines:
        if not line.startswith(("{", "[")):
            continue
        try:
            good.append(orjson.loads(line))
        except orjson.JSONDecodeError:
            continue
    if not good or len(good) * 2 < len(lines):
        return None
    bad = len(lines) - len(good)
    return Parsed(good, "ndjson", (f"bad_lines={bad}",) if bad else ())


def _scalars(value: Any):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _scalars(item)
    elif isinstance(value, list):
        for item in value:
            yield from _scalars(item)
    elif isinstance(value, str | int | float) and not isinstance(value, bool):
        yield value


def _occurs(scalar: Any, source: str) -> bool:
    if isinstance(scalar, str):
        return scalar in source or json.dumps(scalar, ensure_ascii=False)[1:-1] in source
    return str(scalar) in source or f"{scalar:g}" in source


def _repair(text: str) -> Parsed:
    if len(text) > MAX_REPAIR_CHARS:
        return _failed("too_large_for_repair")
    try:
        value = json_repair.loads(text)
    except Exception:  # noqa: BLE001 - the repairer is a third-party parser on hostile input
        return _failed("unparseable")
    if value in ("", [], {}, None):
        return _failed("unparseable")
    if not all(_occurs(scalar, text) for scalar in _scalars(value)):
        return _failed("repair_invented", "repair_attempted")
    return Parsed(value, "repair", ("repaired",))
