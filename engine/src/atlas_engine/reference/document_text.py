"""Plain text out of reference documents: HTML pages as headed sections, PDFs page by page."""

from __future__ import annotations

import re
from pathlib import Path

from selectolax.lexbor import LexborHTMLParser

MAX_SECTIONS = 2000
MAX_SECTION_CHARS = 8000
SKIP_TAGS = ("script", "style", "nav", "footer", "header", "noscript", "aside", "form")


def html_sections(html: str) -> list[tuple[str, str]]:
    """[(heading, text)] in page order; text is the paragraphs and list items under each heading."""
    tree = LexborHTMLParser(html or "")
    for tag in SKIP_TAGS:
        for node in tree.css(tag):
            node.decompose()
    sections: list[tuple[str, list[str]]] = [("", [])]
    for node in tree.css("h1, h2, h3, h4, p, li"):
        text = re.sub(r"\s+", " ", node.text(strip=True)).strip()
        if not text:
            continue
        if node.tag.startswith("h"):
            sections.append((text, []))
        else:
            sections[-1][1].append(text)
    out = [(title, " ".join(parts)[:MAX_SECTION_CHARS]) for title, parts in sections if parts]
    if not out and tree.body is not None:  # pages that keep their text in plain divs
        body = re.sub(r"\s+", " ", tree.body.text(separator=" ")).strip()
        out = [("", body[:MAX_SECTION_CHARS])] if body else []
    return out[:MAX_SECTIONS]


def pdf_pages(path: Path) -> list[tuple[str, str]]:
    import pdfplumber

    pages = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            text = re.sub(r"[ \t]+", " ", page.extract_text() or "").strip()
            if text:
                pages.append((f"page {number}", text[:MAX_SECTION_CHARS]))
    return pages
