"""Classify a response. A challenge or captcha page is a block, never data. We never solve it."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

Kind = Literal[
    "ok", "blocked", "rate_limited", "server_error", "not_found", "not_modified", "other"
]

BLOCK_STATUSES = {401, 403, 406, 451}
SUCCESS_KINDS = {"ok", "not_found", "not_modified"}
FAILURE_KINDS = {"blocked", "rate_limited"}
STRONG_MARKERS = (
    b"just a moment",
    b"cdn-cgi/challenge-platform",
    b"attention required! | cloudflare",
    b"pardon our interruption",
    b"px-captcha",
    b"_incapsula_",
    b"incapsula incident",
    b"verify you are human",
    b"checking your browser",
    b"you have been blocked",
    b"testing whether you are a human visitor",
)
WIDGET_MARKERS = (b"g-recaptcha", b"h-captcha", b"hcaptcha", b"cf-turnstile")
THIN_PAGE_BYTES = 6000


def _has_challenge(body_head: bytes) -> bool:
    lowered = body_head.lower()
    if any(marker in lowered for marker in STRONG_MARKERS):
        return True
    return len(body_head) < THIN_PAGE_BYTES and any(m in lowered for m in WIDGET_MARKERS)


def classify(status: int, headers: Mapping[str, str], body_head: bytes) -> Kind:
    if status == 304:
        return "not_modified"
    if status == 429:
        return "rate_limited"
    if status in BLOCK_STATUSES:
        return "blocked"
    lowered = {k.lower(): v for k, v in headers.items()}
    if "cf-mitigated" in lowered or (status < 600 and _has_challenge(body_head)):
        return "blocked"
    if status in (404, 410):
        return "not_found"
    if 500 <= status < 600:
        return "server_error"
    if 200 <= status < 300:
        return "ok"
    return "other"
