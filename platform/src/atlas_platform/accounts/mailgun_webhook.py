"""POST /api/v1/webhooks/mailgun: Mailgun's signed event webhook.

Trust is the signature, nothing else: HMAC-SHA256(signing key, timestamp + token), constant-time
compare, timestamp within 5 minutes, and a token that has not been seen (replay). Only then is the
event applied. Only `delivered` becomes a delivery receipt, and not when the event is a test-mode
one (Mailgun emits `delivered` with code 650 for `o:testmode`, though nothing is sent). `accepted` is
queued only. Every response is no-store and carries no address.
"""

import hashlib
import hmac
import json
import logging
import threading
import time
from collections import deque
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from atlas_platform.accounts.api import NoStoreRoute
from atlas_platform.accounts.conn import account_conn
from atlas_platform.accounts.mailgun import MailgunConfigError, require_signing_key

log = logging.getLogger("atlas.accounts")
router = APIRouter(prefix="/api/v1/webhooks", route_class=NoStoreRoute)

MAX_AGE_S = 300
MAX_BODY = 64 * 1024
TEST_MODE_CODE = 650
RATE_LIMIT = 60  # rejected requests per client per minute; then 429
_WINDOW_S = 60
# ponytail: in-process, per worker and per client address, counting only requests that FAIL
# verification (a valid signed event is never throttled, so a flood cannot lock Mailgun out).
# Fine for one API container; with several workers the effective ceiling is RATE_LIMIT x workers.
# Upgrade path: a shared counter in Postgres or the proxy. Ceiling stated 2026-11-25.
_hits: dict[str, deque] = {}
_lock = threading.Lock()


def reset_rate_limit() -> None:
    with _lock:
        _hits.clear()


def _over_limit(client: str) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits.setdefault(client, deque())
        while q and now - q[0] > _WINDOW_S:
            q.popleft()
        q.append(now)
        if len(_hits) > 4096:  # bound memory under a spray of addresses
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > _WINDOW_S]:
                del _hits[k]
        return len(q) > RATE_LIMIT


def _json(body: dict, status: int) -> JSONResponse:
    return JSONResponse(body, status_code=status)


def _signature_ok(sig: object, key: str) -> bool:
    if not isinstance(sig, dict):
        return False
    ts, token, given = sig.get("timestamp"), sig.get("token"), sig.get("signature")
    if not all(isinstance(v, str) and v for v in (ts, token, given)):
        return False
    try:
        age = abs(time.time() - int(ts))
    except ValueError:
        return False
    if age > MAX_AGE_S or len(token) > 256:
        return False
    want = hmac.new(key.encode(), (ts + token).encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, given)


def _is_test_mode(data: dict) -> bool:
    status = data.get("delivery-status")
    code = status.get("code") if isinstance(status, dict) else None
    flags = data.get("flags")
    flags = flags if isinstance(flags, dict) else {}
    return (
        str(code) == str(TEST_MODE_CODE)
        or any(flags.get(k) is True for k in ("is-test-mode", "test-mode"))
        or data.get("test-mode") is True
    )


def _outbox_id(data: dict) -> int | None:
    uv = data.get("user-variables")
    raw = uv.get("atlas_outbox_id") if isinstance(uv, dict) else None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _message_id(data: dict) -> str | None:
    msg = data.get("message")
    headers = msg.get("headers") if isinstance(msg, dict) else None
    mid = headers.get("message-id") if isinstance(headers, dict) else None
    return mid.strip().strip("<>") if isinstance(mid, str) and mid.strip() else None


def _event_time(data: dict) -> datetime:
    try:
        return datetime.fromtimestamp(float(data["timestamp"]), UTC)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return datetime.now(UTC)


@router.post("/mailgun")
async def mailgun(request: Request) -> Response:
    try:
        key = require_signing_key()
    except MailgunConfigError:
        log.error("mailgun webhook disabled: MAILGUN_WEBHOOK_SIGNING_KEY is not set")
        return _json({"error": "webhook_unavailable"}, 503)
    client = request.client.host if request.client else "unknown"
    payload: dict = {}
    declared = request.headers.get("content-length", "")
    raw = b"" if declared.isdigit() and int(declared) > MAX_BODY else await request.body()
    if len(raw) <= MAX_BODY:
        try:
            parsed = json.loads(raw)
            payload = parsed if isinstance(parsed, dict) else {}
        except ValueError:
            payload = {}
    sig = payload.get("signature")
    if not _signature_ok(sig, key):
        if _over_limit(client):
            return _json({"error": "rate_limited"}, 429)
        return _json({"error": "invalid_signature"}, 401)
    data = payload.get("event-data")
    data = data if isinstance(data, dict) else {}
    with account_conn(request) as conn:
        token_hash = hashlib.sha256(sig["token"].encode()).digest()
        if not conn.execute("SELECT accounts.webhook_claim(%s)", (token_hash,)).fetchone()[0]:
            return _json({"error": "replayed"}, 409)
        event = data.get("event")
        outbox_id, message_id = _outbox_id(data), _message_id(data)
        ignorable = (
            not isinstance(event, str)
            or outbox_id is None
            or message_id is None
            or _is_test_mode(data)
            or (event == "failed" and data.get("severity") != "permanent")
        )
        if ignorable:
            return _json({"status": "ignored"}, 200)  # 200: a retry would change nothing
        result = conn.execute(
            "SELECT accounts.mail_event(%s, %s, %s, %s, %s)",
            (outbox_id, message_id, event, _event_time(data), hashlib.sha256(raw).digest()),
        ).fetchone()[0]
    return _json({"status": "ok" if result == "recorded" else "ignored"}, 200)
