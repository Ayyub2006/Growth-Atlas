"""Bytes to clean text, conservatively. Never raises; says what it repaired."""

from __future__ import annotations

import codecs
import re
import unicodedata
from dataclasses import dataclass

import ftfy
from charset_normalizer import from_bytes

CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# UTF-8 text mis-decoded as Latin-1/Windows-1252 leaves a lead char (Ã, â, Ã, à) + a continuation.
MOJIBAKE = re.compile(r"[Â-Ãà-â][\u0080-¿]")
BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


@dataclass(frozen=True)
class Decoded:
    text: str
    charset: str
    confidence: float
    repairs: tuple[str, ...]
    replacement_count: int


def decode_text(body: bytes, declared_charset: str | None) -> Decoded:
    try:
        return _decode(body, declared_charset)
    except Exception:  # noqa: BLE001 - decoding hostile bytes must never crash a run
        text = body.decode("utf-8", errors="replace")
        return Decoded(text, "utf-8", 0.1, ("fallback_after_error",), text.count("�"))


def _decode(body: bytes, declared: str | None) -> Decoded:
    text, charset, confidence = _to_text(body, declared)
    repairs: list[str] = []
    text = _repair_mojibake(text, repairs)
    cleaned = CONTROLS.sub("", text)
    if cleaned != text:
        repairs.append("controls_stripped")
    text = unicodedata.normalize("NFC", cleaned)
    return Decoded(text, charset, confidence, tuple(repairs), text.count("�"))


def _to_text(body: bytes, declared: str | None) -> tuple[str, str, float]:
    for bom, encoding in BOMS:
        if body.startswith(bom):
            return body.decode(encoding, errors="replace"), encoding, 1.0
    if declared and _known(declared):
        try:
            return body.decode(declared), declared.lower(), 0.9
        except UnicodeDecodeError:
            pass
    try:
        return body.decode("utf-8"), "utf-8", 0.9
    except UnicodeDecodeError:
        pass
    best = from_bytes(body).best()
    if best is not None:
        return str(best), best.encoding, max(0.0, 1.0 - best.chaos)
    return body.decode("utf-8", errors="replace"), "utf-8", 0.1


def _known(charset: str) -> bool:
    try:
        codecs.lookup(charset)
    except LookupError:
        return False
    return True


def _repair_mojibake(text: str, repairs: list[str]) -> str:
    before = len(MOJIBAKE.findall(text))
    if not before:
        return text
    candidate = ftfy.fix_encoding(text)
    improved = len(MOJIBAKE.findall(candidate)) < before
    if improved and candidate.count("�") <= text.count("�"):
        repairs.append("mojibake_repaired")
        return candidate
    return text
