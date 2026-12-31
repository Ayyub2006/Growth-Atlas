"""Public account endpoints under /api/v1/me (Plan 3 Task 7).

Every response here is `Cache-Control: no-store`, including errors (NoStoreRoute). Nothing returns
or logs an address. Login always answers 202 whether or not the address is known; the only
non-202 is the per-IP limit (429), which says nothing about any address.
"""

import logging
import re
import secrets
from collections.abc import Callable
from typing import Annotated

import psycopg
from fastapi import APIRouter, Form, Query, Request, Response
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from psycopg.errors import InsufficientPrivilege
from pydantic import BaseModel

from atlas_platform.accounts import consent as consent_mod
from atlas_platform.accounts import geoip, keys, links
from atlas_platform.accounts.conn import account_conn

log = logging.getLogger("atlas.accounts")
COOKIE = "__Host-atlas_session"  # __Host-: Secure, Path=/, no Domain
SESSION_MAX_AGE = 30 * 24 * 3600
MAX_SAVED = 3
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
_AREA = re.compile(r"^[a-z0-9-]+/[a-z0-9-]+/[a-z0-9-]+$")
_TOKEN_MAX = 128
Token = Annotated[str | None, Query(max_length=_TOKEN_MAX)]


def _json(body: dict, status: int = 200, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=headers)


class NoStoreRoute(APIRoute):
    """Wraps every handler so that success, validation errors and failures all carry no-store."""

    def get_route_handler(self) -> Callable:
        inner = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                resp = await inner(request)
            except RequestValidationError:
                resp = _json({"error": "invalid_request"}, 422)
            except HTTPException as exc:
                resp = _json({"error": "request_failed"}, exc.status_code)
            except InsufficientPrivilege:  # a database function refused the caller (e.g. an admin function and a non-admin session)
                resp = _json({"error": "forbidden"}, 403)
            except keys.AccountsKeyMissing:
                log.error("accounts disabled: ATLAS_PII_KEY is not set")
                resp = _json({"error": "accounts_unavailable"}, 503)
            except psycopg.OperationalError as exc:
                log.error("database unavailable: %s", type(exc).__name__)  # never the message
                resp = _json({"error": "service_unavailable"}, 503)
            except Exception as exc:  # noqa: BLE001 - class name only: a message may hold an address
                log.error("accounts request failed: %s", type(exc).__name__)
                resp = _json({"error": "internal_error"}, 500)
            resp.headers["Cache-Control"] = "no-store"
            return resp

        return handler


router = APIRouter(prefix="/api/v1/me", route_class=NoStoreRoute)


def _set_session(resp: Response, raw: str) -> None:
    resp.set_cookie(
        COOKIE, raw, max_age=SESSION_MAX_AGE, path="/", secure=True, httponly=True, samesite="lax"
    )


def _clear_session(resp: Response) -> None:
    resp.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")


def _with_account(request: Request, action: Callable) -> Response:
    """Run `action(conn, account_id)` for the session's account, rotating the session on use."""
    raw = request.cookies.get(COOKIE)
    with account_conn(request) as conn:
        account_id = None
        new = keys.new_token()
        if raw and len(raw) <= _TOKEN_MAX:
            row = conn.execute(
                "SELECT accounts.use_session(%s, %s)", (keys.hash_token(raw), keys.hash_token(new))
            ).fetchone()
            account_id = row[0]
        if account_id is None:
            resp = _json({"error": "unauthorized"}, 401)
            if raw:
                _clear_session(resp)
            return resp
        resp = action(conn, account_id)
    if "set-cookie" not in resp.headers:  # erase() already cleared it
        _set_session(resp, new)
    return resp


class LoginBody(BaseModel):
    email: str


@router.post("/login", status_code=202)
def login(body: LoginBody, request: Request) -> Response:
    accepted = _json({"status": "accepted"}, 202)
    email = body.email.strip()
    if len(email) > 254 or not _EMAIL.match(email):
        return accepted
    raw = keys.new_token()
    client = request.client.host if request.client else None
    text = (
        "Your sign-in link for Realty Atlas (single use, valid for 15 minutes):\n\n"
        f"{links.verify_url(raw)}\n\nIf you did not ask for this, ignore this email."
    )
    with account_conn(request) as conn:
        result = conn.execute(
            "SELECT accounts.request_login(%s, %s, %s, %s, %s)",
            (
                email,
                keys.ip_hash(client) if client else None,
                keys.hash_token(raw),
                "Your Realty Atlas sign-in link",
                text,
            ),
        ).fetchone()[0]
    if result == "limited_ip":
        return _json({"error": "rate_limited"}, 429, {"Retry-After": "3600"})
    return accepted  # 'sent' and 'limited_email' look identical from outside


_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_PAGE_HEADERS = {
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "frame-ancestors 'none'",
}


def _same_origin(request: Request) -> bool:
    """A browser POST names its Origin; refuse a foreign one (an absent header is a non-browser)."""
    origin = request.headers.get("origin")
    return origin is None or origin == links.base_url()


def _record_login(conn, account_id: int, request: Request) -> None:
    """Coarse place from the login IP (city/state) and the raw IP, encrypted, for 30 days."""
    client = request.client.host if request.client else None
    ip = geoip.public_ip(client)
    place = geoip.lookup(ip)
    if ip is None and place is None:
        return
    conn.execute(
        "SELECT accounts.record_login(%s, %s, %s, %s, %s)",
        (account_id, ip, place and place.city, place and place.state, place and place.country),
    )


@router.get("/verify")
def verify_page(t: Token = None) -> Response:
    """A GET never consumes the token (mail scanners prefetch links): it only shows a sign-in
    button whose POST carries the token in its body. No database is touched, so the page says
    nothing about whether the token is real."""
    if not t or not _TOKEN_RE.fullmatch(t):
        return _json({"error": "invalid_or_expired_link"}, 400, _PAGE_HEADERS)
    return HTMLResponse(
        "<!doctype html><title>Sign in to Realty Atlas</title><h1>Sign in to Realty Atlas</h1>"
        '<form method="post" action="/api/v1/me/verify">'
        f'<input type="hidden" name="t" value="{t}">'
        '<button type="submit">Sign in</button></form>',
        headers=_PAGE_HEADERS,
    )


@router.post("/verify")
def verify(request: Request, t: Annotated[str, Form(max_length=_TOKEN_MAX)] = "") -> Response:
    """Only this POST consumes the single-use token and sets the session."""
    bad = _json({"error": "invalid_or_expired_link"}, 400, _PAGE_HEADERS)
    if not _same_origin(request) or not _TOKEN_RE.fullmatch(t):
        return bad
    session = keys.new_token()
    with account_conn(request) as conn:
        row = conn.execute(
            "SELECT accounts.verify_login(%s, %s)", (keys.hash_token(t), keys.hash_token(session))
        ).fetchone()
        if row[0] is not None:
            _record_login(conn, row[0], request)
    if row[0] is None:
        return bad
    resp = Response(status_code=303, headers={"Location": "/account", **_PAGE_HEADERS})
    _set_session(resp, session)
    return resp


@router.get("")
def me(request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        saved = [r[0] for r in conn.execute("SELECT accounts.saved_paths(%s)", (account_id,))]
        state = conn.execute("SELECT accounts.account_info(%s)", (account_id,)).fetchone()[0]
        phone = conn.execute("SELECT * FROM accounts.phone_tail(%s)", (account_id,)).fetchall()
        needs_phone = not (phone and phone[0][1])
        return _json(
            {"saved": saved, "alerts": state, "max_saved": MAX_SAVED, "needs_phone": needs_phone}
        )

    return _with_account(request, action)


@router.delete("")
def erase(request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        conn.execute("SELECT accounts.erase(%s)", (account_id,))
        resp = _json({"status": "erased"})
        _clear_session(resp)
        return resp

    return _with_account(request, action)


@router.post("/saved/{area_slug:path}")
def save_area(area_slug: str, request: Request) -> Response:
    path = area_slug.strip("/").lower()

    def action(conn, account_id: int) -> Response:
        if not _AREA.match(path):
            return _json({"error": "unknown_area"}, 404)
        result = conn.execute("SELECT accounts.save_area(%s, %s)", (account_id, path)).fetchone()[0]
        if result == "limit":
            return _json({"error": "saved_area_limit", "max": MAX_SAVED}, 409)
        if result != "ok":
            return _json({"error": "unknown_area"}, 404)
        conn.execute("SELECT accounts.interest_bump(%s, 'area', %s, 2.0)", (account_id, path))
        return _json({"saved": path})

    return _with_account(request, action)


@router.delete("/saved/{area_slug:path}")
def unsave_area(area_slug: str, request: Request) -> Response:
    path = area_slug.strip("/").lower()

    def action(conn, account_id: int) -> Response:
        gone = conn.execute("SELECT accounts.unsave_area(%s, %s)", (account_id, path)).fetchone()[0]
        return _json({"removed": path}) if gone else _json({"error": "not_saved"}, 404)

    return _with_account(request, action)


@router.post("/alerts", status_code=202)
def alerts_on(request: Request) -> Response:
    raw = keys.new_token()
    text = (
        "Confirm that you want a weekly email about the areas you saved on Realty Atlas:\n\n"
        f"{links.confirm_url(raw)}\n\nIf you did not ask for this, ignore this email."
    )

    def action(conn, account_id: int) -> Response:
        result = conn.execute(
            "SELECT accounts.alerts_request(%s, %s, %s, %s)",
            (account_id, keys.hash_token(raw), "Confirm your Realty Atlas alerts", text),
        ).fetchone()[0]
        if result == "already_on":
            return _json({"status": "on"})
        return _json({"status": "confirmation_sent"}, 202)

    return _with_account(request, action)


@router.delete("/alerts")
def alerts_off(request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        conn.execute("SELECT accounts.unsubscribe(%s)", (account_id,))
        return _json({"status": "off"})

    return _with_account(request, action)


@router.get("/alerts/confirm")
def alerts_confirm(request: Request, t: Token = None) -> Response:
    if not t:
        return _json({"error": "invalid_or_expired_link"}, 400)
    with account_conn(request) as conn:
        row = conn.execute("SELECT accounts.alerts_confirm(%s)", (keys.hash_token(t),)).fetchone()
    if row[0] is None:
        return _json({"error": "invalid_or_expired_link"}, 400)
    return _json({"status": "alerts_on"})


def _signed(a: str, s: str) -> int | None:
    if not a.isdigit() or len(a) > 18 or not re.fullmatch(r"[0-9a-f]{64}", s):
        return None
    return int(a) if links.unsubscribe_valid(int(a), s) else None


@router.get("/unsubscribe")
def unsubscribe_page(a: str = "", s: str = "") -> Response:
    """A GET never changes state (mail scanners prefetch links): it shows a confirm button."""
    if _signed(a, s) is None:
        return _json({"error": "invalid_link"}, 400)
    return HTMLResponse(
        "<!doctype html><title>Unsubscribe</title><p>Stop the weekly Realty Atlas emails?</p>"
        f'<form method="post" action="/api/v1/me/unsubscribe?a={a}&amp;s={s}">'
        '<button type="submit">Unsubscribe</button></form>',
        headers={"Referrer-Policy": "no-referrer"},
    )


@router.post("/unsubscribe")
def unsubscribe(request: Request, a: str = "", s: str = "") -> Response:
    """The signed POST unsubscribes, no login: the form button and RFC 8058 one-click both land here."""
    account_id = _signed(a, s)
    if account_id is None:
        return _json({"error": "invalid_link"}, 400)
    with account_conn(request) as conn:
        conn.execute("SELECT accounts.unsubscribe(%s)", (account_id,))
    return HTMLResponse("<!doctype html><title>Unsubscribed</title><p>You are unsubscribed.</p>")


# ---- Task 7b: consent, phone, location, interest, "Your data" ---------------------------------


class ConsentBody(BaseModel):
    notice_version: str


class PhoneBody(BaseModel):
    phone: str


class CodeBody(BaseModel):
    code: str


class PreciseBody(BaseModel):
    lat: float
    lon: float


class InterestBody(BaseModel):
    kind: str
    key: str


_INDIA_MOBILE = re.compile(r"[6-9][0-9]{9}")
_E164 = re.compile(r"\+[1-9][0-9]{9,14}")
_INTEREST_KEY = {
    "area": re.compile(r"[a-z0-9-]{1,40}/[a-z0-9-]{1,40}/[a-z0-9-]{1,40}"),
    "ptype": re.compile(r"flat|house|plot"),
    "budget": re.compile(r"[0-9]{1,4}-[0-9]{1,4}"),  # a lakh band such as 50-75, never an amount
}
OTP_BODY = "Your Realty Atlas code is {code}. It expires in 10 minutes. Do not share it."


def _normalise_phone(raw: str) -> str | None:
    digits = re.sub(r"[\s().-]", "", raw)
    if _INDIA_MOBILE.fullmatch(digits):
        return "+91" + digits
    return digits if _E164.fullmatch(digits) else None


def _otp_hash(account_id: int, code: str) -> bytes:
    return bytes.fromhex(keys.keyed("otp", f"{account_id}|{code}"))


def _granted(conn, account_id: int, purpose: str) -> bool:
    return conn.execute("SELECT accounts.consent_active(%s, %s)", (account_id, purpose)).fetchone()[
        0
    ]


def _need_consent(purpose: str) -> Response:
    return _json({"error": "consent_required", "purpose": purpose}, 403)


@router.put("/consent/{purpose}")
def consent_grant(purpose: str, body: ConsentBody, request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        if purpose not in consent_mod.PURPOSES:
            return _json({"error": "unknown_purpose"}, 404)
        if body.notice_version != consent_mod.NOTICE_VERSION:
            return _json(
                {"error": "notice_version_mismatch", "current": consent_mod.NOTICE_VERSION}, 409
            )
        conn.execute(
            "SELECT accounts.consent_set(%s, %s, true, %s)",
            (account_id, purpose, consent_mod.NOTICE_VERSION),
        )
        return _json({"purpose": purpose, "granted": True})

    return _with_account(request, action)


@router.delete("/consent/{purpose}")
def consent_withdraw(purpose: str, request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        if purpose not in consent_mod.PURPOSES:
            return _json({"error": "unknown_purpose"}, 404)
        conn.execute(
            "SELECT accounts.consent_set(%s, %s, false, %s)",
            (account_id, purpose, consent_mod.NOTICE_VERSION),
        )
        return _json({"purpose": purpose, "granted": False})

    return _with_account(request, action)


@router.post("/phone", status_code=202)
def phone_add(body: PhoneBody, request: Request) -> Response:
    phone = _normalise_phone(body.phone)

    def action(conn, account_id: int) -> Response:
        if phone is None:
            return _json({"error": "invalid_phone"}, 400)
        code = f"{secrets.randbelow(10**6):06d}"
        result = conn.execute(
            "SELECT accounts.phone_request(%s, %s, %s, %s)",
            (account_id, phone, _otp_hash(account_id, code), OTP_BODY.format(code=code)),
        ).fetchone()[0]
        if result == "limited":
            return _json({"error": "rate_limited"}, 429, {"Retry-After": "3600"})
        return _json({"status": "code_sent"}, 202)

    return _with_account(request, action)


@router.post("/phone/verify")
def phone_verify(body: CodeBody, request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        if not re.fullmatch(r"[0-9]{6}", body.code):
            return _json({"error": "bad"}, 400)
        result = conn.execute(
            "SELECT accounts.phone_verify(%s, %s)", (account_id, _otp_hash(account_id, body.code))
        ).fetchone()[0]
        return _json({"status": "verified"}) if result == "ok" else _json({"error": result}, 400)

    return _with_account(request, action)


@router.delete("/phone")
def phone_delete(request: Request) -> Response:
    """The verified phone is required for a profile; it is replaced, not removed (erase /me)."""

    def action(conn, account_id: int) -> Response:
        return _json({"error": "phone_required"}, 409)

    return _with_account(request, action)


@router.post("/location/precise")
def precise_set(body: PreciseBody, request: Request) -> Response:
    """Only ever called from the visitor's click on "Show what's near me"."""

    def action(conn, account_id: int) -> Response:
        if not _granted(conn, account_id, "precise_location"):
            return _need_consent("precise_location")
        if not (-90 <= body.lat <= 90 and -180 <= body.lon <= 180):
            return _json({"error": "invalid_coordinates"}, 400)
        lat, lon = (
            round(body.lat, 2),
            round(body.lon, 2),
        )  # about 1.1 km; the raw reading is dropped
        conn.execute(
            "SELECT accounts.precise_set(%s, %s::numeric, %s::numeric)", (account_id, lat, lon)
        )
        return _json({"lat": lat, "lon": lon})

    return _with_account(request, action)


@router.delete("/location/precise")
def precise_delete(request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        conn.execute("SELECT accounts.precise_clear(%s)", (account_id,))
        return _json({"status": "cleared"})

    return _with_account(request, action)


@router.post("/interest")
def interest_add(body: InterestBody, request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        pattern = _INTEREST_KEY.get(body.kind)
        if pattern is None or not pattern.fullmatch(body.key):
            return _json({"error": "invalid_interest"}, 400)
        recorded = conn.execute(
            "SELECT accounts.interest_bump(%s, %s, %s, 1.0)", (account_id, body.kind, body.key)
        ).fetchone()[0]
        return _json({"recorded": recorded})

    return _with_account(request, action)


@router.delete("/interest")
def interest_reset(request: Request) -> Response:
    def action(conn, account_id: int) -> Response:
        conn.execute("SELECT accounts.interest_reset(%s)", (account_id,))
        return _json({"status": "reset"})

    return _with_account(request, action)


@router.get("/data")
def your_data(request: Request) -> Response:
    """Everything held about the signed-in visitor, except the email and the full phone number."""

    def action(conn, account_id: int) -> Response:
        def one(sql):
            return conn.execute(sql, (account_id,)).fetchall()

        consents = {p: g for p, g in one("SELECT * FROM accounts.consent_state(%s)")}
        history = [
            {"purpose": p, "action": a, "notice_version": v, "at": at.isoformat()}
            for p, a, v, at in one("SELECT * FROM accounts.consent_history(%s)")
        ]
        phone = one("SELECT * FROM accounts.phone_tail(%s)")
        place = one("SELECT * FROM accounts.location_info(%s)")
        location = None
        if place:
            city, state, lat, lon = place[0]
            precise = None if lat is None else {"lat": float(lat), "lon": float(lon)}
            location = {"city": city, "state": state, "precise": precise}
        return _json(
            {
                "notice_version": consent_mod.NOTICE_VERSION,
                "profile_complete": bool(phone and phone[0][1]),
                "consents": consents,
                "consent_history": history,
                "phone": {"masked": "******" + phone[0][0], "verified": phone[0][1]}
                if phone
                else None,
                "location": location,
                "interests": [
                    {"kind": k, "key": key, "score": score}
                    for k, key, score in one("SELECT * FROM accounts.interest_scores(%s)")
                ],
                "saved": [r[0] for r in one("SELECT accounts.saved_paths(%s)")],
                "alerts": one("SELECT accounts.account_info(%s)")[0][0],
            }
        )

    return _with_account(request, action)
