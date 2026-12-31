"""Ad serving (Plan 3 Task 2 + A2).

An ad server failure must never reach the page: every error path returns the five house
placeholders with HTTP 200. Candidate rows and delivery totals are cached in process for 60 s;
the per-view decision (delivery.decide_page) is cheap and runs on every request. The HTTP response
carries Cache-Control and an ETag.
"""

import hashlib
import json
import time
from datetime import UTC, date, datetime, timedelta

import psycopg

from atlas_platform.ads import SLOTS, delivery, tokens

ROTATION_S = delivery.ROTATION_S
CACHE_TTL_S = 60
CACHE_MAX_PAGES = 2000
MAX_PAGE_LEN = 200
IST = timedelta(hours=5, minutes=30)
AD_FIELDS = (
    "ad_id",
    "placement_id",
    "advertiser",
    "headline",
    "body",
    "image_url",
    "cta_url",
    "rera_project_no",
    "rera_agent_no",
    "rera_qr_asset",
    "creative_format",
)
pick = delivery.pick


def now_epoch() -> int:
    return int(time.time())


def monotonic() -> float:
    return time.monotonic()


def today_ist() -> date:
    return (datetime.now(UTC) + IST).date()


def normalise_page(path: str) -> str | None:
    page = path.strip().strip("/").lower()
    return page if 0 < len(page) <= MAX_PAGE_LEN else None


def placeholders() -> list[dict]:
    return [{"slot": s, "kind": "house"} for s in SLOTS]


def fetch_candidates(conn: psycopg.Connection, page: str, day: date) -> list[dict]:
    rows = conn.execute("SELECT ads.serve_page(%s, %s)", (page, day)).fetchall()
    return [r[0] for r in rows]


def fetch_live(conn: psycopg.Connection, placement_ids: list[int]) -> set[int]:
    """Placements still servable right now (not killed, paused or unapproved): one indexed read per
    request, so a kill switch bites before the cached candidate rows expire."""
    if not placement_ids:
        return set()
    rows = conn.execute("SELECT ads.placements_live(%s::bigint[])", (placement_ids,)).fetchall()
    return {r[0] for r in rows}


def fetch_totals(conn: psycopg.Connection, day: date) -> list[tuple]:
    return [tuple(r) for r in conn.execute("SELECT * FROM ads.delivery_totals(%s)", (day,))]


def fetch_session_counts(conn: psycopg.Connection, session: str, day: date) -> dict:
    rows = conn.execute("SELECT * FROM ads.session_impressions(%s, %s)", (session, day))
    return {ad_id: n for ad_id, n in rows}


def render(
    decision: delivery.Decision, epoch: int, page: str, holds: dict | None = None
) -> list[dict]:
    """The five slots of the response. A sponsored slot carries the view's `hold_id` and a token
    (HMAC over hold_id, placement, page, slot, issued_at) that the beacon must echo; a chosen
    candidate without a hold cannot be counted later, so it is shown as house."""
    holds = holds or {}
    out = []
    for slot in SLOTS:
        chosen = decision.chosen.get(slot)
        if chosen is None or chosen["placement_id"] not in holds:
            out.append({"slot": slot, "kind": "house"})
            continue
        hold_id = holds[chosen["placement_id"]]
        ad = {k: chosen[k] for k in AD_FIELDS}
        issued = epoch // 60 * 60  # per minute, so the body and ETag stay stable and cacheable
        token = tokens.sign(chosen["placement_id"], page, slot, issued, hold_id)
        sponsored = {"slot": slot, "kind": "sponsored", "ad_kind": chosen["kind"]}
        out.append(
            {**sponsored, **ad, "issued_at": issued, "hold_id": hold_id, "view_token": token}
        )
    return out


def etag_for(body: bytes) -> str:
    return '"' + hashlib.sha256(body).hexdigest()[:20] + '"'


def encode(page: str, slots: list[dict]) -> bytes:
    return json.dumps(
        {"page": page, "slots": slots}, separators=(",", ":"), sort_keys=True
    ).encode()


class CandidateCache:
    """Small TTL cache (CACHE_TTL_S) keyed by page, plus one key for delivery totals. Bounded: it
    is cleared when it grows too large."""

    def __init__(self) -> None:
        self._items: dict = {}

    def get(self, key):
        hit = self._items.get(key)
        if hit and hit[0] > monotonic():
            return hit[1]
        return None

    def put(self, key, value) -> None:
        if len(self._items) >= CACHE_MAX_PAGES:
            self._items.clear()
        self._items[key] = (monotonic() + CACHE_TTL_S, value)
