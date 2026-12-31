"""POST /api/v1/t: the first-party event collector (Plan 3 Task 7c).

`navigator.sendBeacon` sends a JSON string as text/plain, so the body is parsed regardless of
Content-Type. Every response is `Cache-Control: no-store`. A batch is all-or-nothing: one invalid or
oversize event rejects it whole, so a client bug is loud instead of silently losing events.
Nothing here logs or returns an address, a query or a cookie value.
"""

import json
import logging

import psycopg
from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from atlas_platform.accounts.api import COOKIE as SESSION_COOKIE
from atlas_platform.ads.conn import app_conn, writable
from atlas_platform.analytics import collector
from atlas_platform.analytics.model import (
    MAX_BODY_BYTES,
    MAX_EVENT_BYTES,
    MAX_EVENTS,
    Batch,
    Forget,
)
from atlas_platform.analytics.ratelimit import RateLimiter

log = logging.getLogger("atlas.analytics")
router = APIRouter(prefix="/api/v1/t")
limiter = RateLimiter(limit=30)  # batches per minute per client address


def _reply(status: int, error: str | None = None, headers: dict | None = None) -> Response:
    body = None if error is None else json.dumps({"error": error})
    resp = Response(body, status_code=status, media_type="application/json" if body else None)
    resp.headers["Cache-Control"] = "no-store"
    for k, v in (headers or {}).items():
        resp.headers[k] = v
    return resp


class _TooLarge(Exception):
    pass


async def _body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise _TooLarge
    chunks, size = [], 0
    async for (
        chunk
    ) in request.stream():  # a chunked body has no Content-Length: cap it as it arrives
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise _TooLarge
        chunks.append(chunk)
    return b"".join(chunks)


def _gate(request: Request) -> Response | None:
    ip = request.client.host if request.client else "unknown"
    if not limiter.allow(ip):
        return _reply(429, "rate_limited", {"Retry-After": "60"})
    return None


def _guarded(work) -> Response:
    try:
        work()
    except psycopg.OperationalError as exc:
        log.error("analytics database unavailable: %s", type(exc).__name__)
        return _reply(503, "service_unavailable")
    except Exception as exc:  # noqa: BLE001 - class name only: a message could hold a query or id
        log.error("analytics write failed: %s", type(exc).__name__)
        return _reply(500, "internal_error")
    return _reply(204)


@router.post("")
async def collect(request: Request) -> Response:
    if (limited := _gate(request)) is not None:
        return limited
    try:
        raw = await _body(request)
    except _TooLarge:
        return _reply(413, "payload_too_large")
    try:
        doc = json.loads(raw)
    except (
        ValueError,
        RecursionError,
    ):  # deeply nested arrays raise RecursionError, not ValueError
        return _reply(400, "invalid_json")
    events = doc.get("events") if isinstance(doc, dict) else None
    if isinstance(events, list) and len(events) > MAX_EVENTS:
        return _reply(413, "too_many_events")
    if isinstance(events, list) and any(
        len(json.dumps(e, separators=(",", ":"))) > MAX_EVENT_BYTES for e in events
    ):
        return _reply(413, "event_too_large")
    try:
        batch = Batch.model_validate(doc)
    except ValidationError:
        return _reply(400, "invalid_request")  # never echo the offending value
    headers = request.headers
    args = {
        "ip": request.client.host if request.client else None,
        "user_agent": headers.get("user-agent"),
        "host": headers.get("host", ""),
        "do_not_track": headers.get("dnt") == "1" or headers.get("sec-gpc") == "1",
        "session": request.cookies.get(SESSION_COOKIE),
    }

    def work() -> None:
        with app_conn(request.app) as conn, writable(conn):
            collector.record(conn, batch, **args)

    return await run_in_threadpool(_guarded, work)


@router.post("/forget")
async def forget(request: Request) -> Response:
    """The visitor withdrew consent: delete what was stored under their persistent id."""
    if (limited := _gate(request)) is not None:
        return limited
    try:
        body = Forget.model_validate(json.loads(await _body(request)))
    except (_TooLarge, ValueError, RecursionError, ValidationError):
        return _reply(400, "invalid_request")

    def work() -> None:
        with app_conn(request.app) as conn, writable(conn):
            collector.forget(conn, body.vid)

    return await run_in_threadpool(_guarded, work)
