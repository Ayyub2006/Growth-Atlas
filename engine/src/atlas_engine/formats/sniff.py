"""Decide what a body really is from its bytes. The declared type is a hint, never the truth."""

from __future__ import annotations

import codecs
import csv
import io
import re
import zipfile
from dataclasses import dataclass

import orjson

HEAD_BYTES = 8192
MAX_ZIP_PEEK = 200
CONTROL = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f]")
XML_ROOT = re.compile(r"<([A-Za-z_][\w:.\-]*)")
HTML_ROOTS = frozenset(
    {
        "html",
        "head",
        "body",
        "div",
        "span",
        "p",
        "a",
        "ul",
        "ol",
        "li",
        "table",
        "thead",
        "tbody",
        "tr",
        "td",
        "th",
        "section",
        "article",
        "main",
        "nav",
        "header",
        "footer",
        "aside",
        "form",
        "input",
        "button",
        "label",
        "select",
        "textarea",
        "img",
        "picture",
        "figure",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "meta",
        "link",
        "script",
        "style",
        "title",
        "strong",
        "em",
        "b",
        "i",
        "br",
        "hr",
        "iframe",
        "video",
        "audio",
        "details",
        "summary",
        "dl",
        "dt",
        "dd",
        "pre",
        "code",
        "blockquote",
    }
)
HTML_HINT = re.compile(
    r"<(?:" + "|".join(sorted(HTML_ROOTS, key=len, reverse=True)) + r")\b", re.IGNORECASE
)
UTF16_NUL_SHARE = 0.4
UTF16_OTHER_SHARE = 0.1
CHARSET = re.compile(r"charset=([\w\-]+)", re.IGNORECASE)
DELIMITERS = (",", ";", "\t", "|")
DECLARED_FAMILIES = {
    "text/html": {"html"},
    "application/xhtml+xml": {"html"},
    "application/json": {"json", "ndjson"},
    "application/ld+json": {"json"},
    "application/x-ndjson": {"ndjson"},
    "text/csv": {"csv"},
    "application/pdf": {"pdf"},
    "application/xml": {"xml", "sitemap", "rss"},
    "text/xml": {"xml", "sitemap", "rss"},
    "application/rss+xml": {"rss"},
    "application/atom+xml": {"rss"},
    "application/gzip": {"gzip"},
    "application/zip": {"zip", "xlsx"},
}


@dataclass(frozen=True)
class Sniffed:
    kind: str
    confidence: float
    notes: tuple[str, ...] = ()


def sniff(body: bytes, declared: str | None, url: str) -> Sniffed:
    """Total: never raises. Unknown or broken input becomes a low-confidence kind."""
    try:
        found = _sniff(body, declared)
    except Exception:  # noqa: BLE001 - classification of hostile bytes must not crash a run
        return Sniffed("binary", 0.1, ("sniff_error",))
    return _with_mismatch_note(found, declared)


def _with_mismatch_note(found: Sniffed, declared: str | None) -> Sniffed:
    mime = (declared or "").split(";")[0].strip().lower()
    family = DECLARED_FAMILIES.get(mime)
    if family and found.kind not in family and found.kind != "text":
        note = f"declared {mime} but body looks like {found.kind}"
        return Sniffed(found.kind, found.confidence, (*found.notes, note))
    return found


def _utf16_guess(head: bytes) -> str | None:
    """Byte-order guess for BOM-less UTF-16: ASCII-range text leaves NULs in one byte lane."""
    half = len(head) // 2
    if half < 2:
        return None
    odd, even = head[1::2].count(0), head[0::2].count(0)
    if odd > UTF16_NUL_SHARE * half and even < UTF16_OTHER_SHARE * half:
        return "utf-16-le"
    if even > UTF16_NUL_SHARE * half and odd < UTF16_OTHER_SHARE * half:
        return "utf-16-be"
    return None


def _sniff(body: bytes, declared: str | None = None) -> Sniffed:
    head = body[:HEAD_BYTES]
    if not body:
        return Sniffed("text", 0.5, ("empty",))
    magic = _magic(body, head)
    if magic:
        return magic
    hint = _utf16_guess(head) if b"\x00" in head and not head.startswith(BOMS) else None
    text = head.decode(hint, errors="replace") if hint else _text_head(head)
    if text is None:
        return Sniffed("binary", 0.8)
    found = _classify_text(text.lstrip("\ufeff \t\r\n"))
    if hint:
        return Sniffed(found.kind, found.confidence, (*found.notes, f"charset_hint={hint}"))
    return found


BOMS = (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)


def _magic(body: bytes, head: bytes) -> Sniffed | None:
    if head.startswith(b"%PDF"):
        return Sniffed("pdf", 0.99)
    if head.startswith(b"\x1f\x8b"):
        return Sniffed("gzip", 0.99)
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return Sniffed("xls", 0.95)
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return Sniffed(_zip_kind(body), 0.95)
    return None


def _zip_kind(body: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            names = archive.namelist()[:MAX_ZIP_PEEK]
    except (zipfile.BadZipFile, OSError, ValueError):
        return "zip"
    if "[Content_Types].xml" in names and any(n.startswith("xl/") for n in names):
        return "xlsx"
    return "zip"


def _text_head(head: bytes) -> str | None:
    for bom, encoding in (
        (codecs.BOM_UTF32_LE, "utf-32"),
        (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
    ):
        if head.startswith(bom):
            return head.decode(encoding, errors="replace")
    if b"\x00" in head:
        return None
    if len(CONTROL.findall(head)) > max(3, len(head) // 20):
        return None
    return head.decode("utf-8", errors="replace")


def _classify_text(text: str) -> Sniffed:
    if text.startswith("<"):
        return _classify_markup(text)
    if text.startswith(("{", "[")):
        return Sniffed("ndjson", 0.8) if _is_ndjson(text) else Sniffed("json", 0.85)
    if _is_csv(text):
        return Sniffed("csv", 0.7)
    return Sniffed("text", 0.5)


def _classify_markup(text: str) -> Sniffed:
    lowered = text[:2000].lower()
    if lowered.startswith(("<!doctype html", "<html")):
        return Sniffed("html", 0.95)
    match = XML_ROOT.search(re.sub(r"<\?xml[^>]*\?>|<!--.*?-->", "", text[:4000], flags=re.DOTALL))
    root = match.group(1).split(":")[-1].lower() if match else ""
    if root in ("rss", "feed", "rdf"):
        return Sniffed("rss", 0.9)
    if root in ("urlset", "sitemapindex"):
        return Sniffed("sitemap", 0.95)
    if root in HTML_ROOTS or HTML_HINT.search(text[:4000]):
        return Sniffed("html", 0.85)
    return Sniffed("xml", 0.7)


def _is_ndjson(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()][:5]
    if len(lines) < 2 or not all(line.startswith("{") for line in lines):
        return False
    try:
        for line in lines[:-1]:  # the last line may be cut by the head window
            orjson.loads(line)
    except orjson.JSONDecodeError:
        return False
    return True


def _is_csv(text: str) -> bool:
    """Consistent field counts across the first records, read with a real CSV parser (quotes and quoted newlines)."""
    if _is_csv_by_lines(text):
        return True
    for delimiter in DELIMITERS:
        try:
            records = [
                r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter) if r
            ][:8]
        except csv.Error:
            continue
        complete = records[:-1] if len(records) > 2 else records  # the head may cut the last record
        counts = {len(r) for r in complete}
        if len(complete) >= 2 and len(counts) == 1 and counts.pop() >= 2:
            return True
    return False


def _is_csv_by_lines(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()][:6]
    if len(lines) < 2:
        return False
    for delimiter in DELIMITERS:
        counts = [line.count(delimiter) for line in lines]
        if counts[0] >= 1 and len(set(counts)) == 1:
            return True
    return False
