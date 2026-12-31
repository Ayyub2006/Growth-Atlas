"""Measurement beacons (Plan 3 Task 3).

Counting rules (Plan 3 Global Constraints):
- an impression counts only with visible_ms >= 1000 and visible_ratio >= 0.5 (the database CHECK
  repeats this, so no code path can store an unviewable impression);
- one row per (session, slot, ad, event type, minute): duplicates are dropped by the primary key;
- bot user agents are dropped; unknown ads or ads in another slot are dropped.
"""

import re
import time
from datetime import UTC, datetime, timedelta
from typing import Literal

import psycopg
from pydantic import BaseModel, Field

MIN_VISIBLE_MS = 1000
MIN_VISIBLE_RATIO = 0.5
# ponytail: a plain substring list, not a bot-detection service. Catches declared crawlers and
# HTTP libraries only; a bot that spoofs a browser UA is counted. Ceiling: revisit if lead-quality
# or impression audits show inflation (compare with the web server logs' own bot filter).
BOT_MARKERS = (
    "bot", "crawl", "spider", "slurp", "headless", "lighthouse", "pagespeed", "phantomjs",
    "python-requests", "python-urllib", "curl/", "wget", "go-http-client", "okhttp", "java/",
    "facebookexternalhit", "preview", "monitor", "uptime", "pingdom",
)  # fmt: skip
_BOT_RE = re.compile("|".join(re.escape(m) for m in BOT_MARKERS), re.IGNORECASE)


class Beacon(BaseModel):
    session_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    page: str = Field(min_length=1, max_length=200)
    slot: Literal["strip", "feature", "band", "card1", "card2"]
    placement_id: int = Field(gt=0)
    issued_at: int = Field(gt=0)
    hold_id: str = Field(pattern=r"^[0-9a-f]{32}$")  # the view this beacon belongs to
    view_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    # lead_submitted is deliberately absent: leads reach the funnel only through
    # ads.record_verified_lead, a server-side function the public role cannot call.
    event: Literal["impression", "open", "form_start"]
    visible_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    visible_ratio: float | None = Field(default=None, ge=0, le=1)


class RenewRequest(BaseModel):
    """Renew the hold behind a rendered slot (the page calls this as the slot nears the viewport)."""

    page: str = Field(min_length=1, max_length=200)
    slot: Literal["strip", "feature", "band", "card1", "card2"]
    placement_id: int = Field(gt=0)
    issued_at: int = Field(gt=0)
    hold_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    view_token: str = Field(pattern=r"^[0-9a-f]{64}$")


def now_epoch() -> int:
    return int(time.time())


def is_bot(user_agent: str | None) -> bool:
    return not user_agent or bool(_BOT_RE.search(user_agent))


def is_viewable(b: Beacon) -> bool:
    if b.event != "impression":
        return True
    return (b.visible_ms or 0) >= MIN_VISIBLE_MS and (b.visible_ratio or 0) >= MIN_VISIBLE_RATIO


def ist_day(epoch: int):
    return (datetime.fromtimestamp(epoch, UTC) + timedelta(hours=5, minutes=30)).date()


def record(conn: psycopg.Connection, b: Beacon, now: int | None = None) -> bool:
    """Store one beacon against its live placement; True if a new row was written.

    The caller has already verified the view token. The database re-checks that the placement is
    live today (IST), unpaused and approved+verified, so a stale or spoofed id counts nothing.

    The API pool is read-only by default, so on an autocommit connection the insert runs in its
    own transaction that switches read-only off for that transaction only (SET LOCAL as the first
    statement); it reverts at COMMIT, so nothing leaks to the next request on the pooled
    connection. The write itself is the SECURITY DEFINER function ads.record_event.
    """
    epoch = now_epoch() if now is None else now
    page = b.page.strip("/").lower()
    params = (b.session_id, page, b.slot, b.placement_id, b.event, epoch // 60 * 60, b.visible_ms,
              b.visible_ratio, b.view_token, ist_day(epoch), b.hold_id)  # fmt: skip
    sql = (
        "SELECT ads.record_event(%s::text, %s::text, %s::text, %s::bigint, %s::text, "
        "to_timestamp(%s), %s::integer, %s::real, %s::text, %s::date, %s::text)"
    )
    if conn.autocommit:
        with conn.transaction():
            conn.execute("SET LOCAL transaction_read_only = off")
            return conn.execute(sql, params).fetchone()[0]
    return conn.execute(sql, params).fetchone()[0]


def record_verified_lead(
    conn: psycopg.Connection, placement_id: int, lead_id: int, now: int | None = None
) -> bool:
    """Trusted server path (admin/jobs role, never the public API): count one delivered,
    OTP-verified lead against its placement. Once per lead_id."""
    epoch = now_epoch() if now is None else now
    row = conn.execute(
        "SELECT ads.record_verified_lead(%s, %s, to_timestamp(%s))", (placement_id, lead_id, epoch)
    ).fetchone()
    return row[0]
