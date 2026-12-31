"""Turn any fetched body into text we can redact, store and parse. Total by construction.

Outcomes: an `Extracted`, `UnsupportedContent` (not something we store) or `ExtractFailed`
(corrupt, hostile or unsupported container). Nothing else can escape.
"""

from __future__ import annotations

import asyncio
import io
import re
from dataclasses import dataclass, field

from atlas_engine.formats.containers import unwrap
from atlas_engine.formats.decode import decode_text
from atlas_engine.formats.sandbox import SandboxError, run_isolated
from atlas_engine.formats.sniff import sniff
from atlas_engine.formats.tabular import parse_tabular, parse_workbook, table_to_ndjson

CHARSET = re.compile(r"charset=([\w\-]+)", re.IGNORECASE)
NON_TEXT_PREFIXES = ("image/", "video/", "audio/", "font/")
OUTPUT_TYPES = {
    "html": "text/html",
    "json": "application/json",
    "ndjson": "application/x-ndjson",
    "xml": "application/xml",
    "sitemap": "application/xml",
    "rss": "application/rss+xml",
    "text": "text/plain",
    "pdf": "text/plain",
    "csv": "application/x-ndjson",
    "xlsx": "application/x-ndjson",
    "xls": "application/x-ndjson",
}


class UnsupportedContent(ValueError):
    """The content is not something we store."""


class ExtractFailed(Exception):
    """The body could not be turned into text. Carries only an error type, never body data."""


@dataclass(frozen=True)
class Extracted:
    text: str
    content_type: str
    sniffed_kind: str
    charset: str | None
    meta: dict = field(default_factory=dict)


def _pdf_text(body: bytes) -> str:
    """Runs in the sandbox process."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(body)) as pdf:
        return "\n\n".join((page.extract_text() or "") for page in pdf.pages)


async def extract(body: bytes, content_type: str | None, url: str) -> Extracted:
    try:
        return await _extract(body, content_type, url)
    except (UnsupportedContent, ExtractFailed):
        raise
    except SandboxError as exc:
        raise ExtractFailed(str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - decoding untrusted bytes must never crash a run
        raise ExtractFailed(type(exc).__name__) from None


def _meta(declared: str, sniffed) -> dict:
    return {
        "declared": declared,
        "sniffed_kind": sniffed.kind,
        "sniff_confidence": sniffed.confidence,
        "sniff_notes": list(sniffed.notes),
        "container": [],
        "repairs": [],
    }


async def _extract(body: bytes, content_type: str | None, url: str) -> Extracted:
    declared = (content_type or "").split(";")[0].strip().lower()
    match = CHARSET.search(content_type or "")
    sniffed = sniff(body, content_type, url)
    meta = _meta(declared, sniffed)
    kind = sniffed.kind
    if kind in ("gzip", "zip"):
        body, kind = await _unwrap(body, kind, url, meta)
    if kind == "binary" or (declared.startswith(NON_TEXT_PREFIXES) and kind in ("text", "binary")):
        raise UnsupportedContent(f"unsupported content type: {declared or kind}")
    hint = next((n.split("=", 1)[1] for n in sniffed.notes if n.startswith("charset_hint=")), None)
    charset = hint or (match.group(1) if match else None)
    return await _to_text(body, kind, charset, meta)


async def _unwrap(body: bytes, kind: str, url: str, meta: dict) -> tuple[bytes, str]:
    unwrapped = await asyncio.to_thread(unwrap, body, kind)
    if not unwrapped.parts:
        raise ExtractFailed(unwrapped.notes[0] if unwrapped.notes else "empty_container")
    if len(unwrapped.parts) > 1:
        raise ExtractFailed("multi_part_archive_unsupported")
    inner = unwrapped.parts[0].body
    inner_sniff = sniff(inner, None, url)
    if inner_sniff.kind in ("gzip", "zip"):
        raise ExtractFailed("nested_container_unsupported")
    meta["container"].append(kind)
    meta["outer_kind"] = kind
    meta.update(
        sniffed_kind=inner_sniff.kind,
        sniff_confidence=inner_sniff.confidence,
        sniff_notes=[*meta["sniff_notes"], *inner_sniff.notes],
    )
    return inner, inner_sniff.kind


async def _to_text(body: bytes, kind: str, charset: str | None, meta: dict) -> Extracted:
    out_type = OUTPUT_TYPES.get(kind, "text/plain")
    if kind == "pdf":
        text = await run_isolated(_pdf_text, body)
        return Extracted(text, out_type, kind, None, meta)
    if kind == "csv":
        table = await asyncio.to_thread(parse_tabular, body, "csv")
        meta["table"] = {"dialect": table.dialect, "truncated": table.truncated}
        return Extracted(table_to_ndjson([table]), out_type, kind, None, meta)
    if kind in ("xlsx", "xls"):
        tables = await parse_workbook(body, kind)
        meta["table"] = {"sheets": len(tables), "truncated": any(t.truncated for t in tables)}
        return Extracted(table_to_ndjson(tables), out_type, kind, None, meta)
    decoded = await asyncio.to_thread(decode_text, body, charset)
    meta.update(
        charset=decoded.charset,
        charset_confidence=decoded.confidence,
        repairs=list(decoded.repairs),
        replacement_count=decoded.replacement_count,
    )
    return Extracted(decoded.text, out_type, kind, decoded.charset, meta)
