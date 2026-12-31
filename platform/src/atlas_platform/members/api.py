"""Member endpoints under /api/v1/auth: sign up, sign in, sign out, who am I, change password, and the admin console (users, roles, audit, authenticator step-up).

Every response is `Cache-Control: no-store`. A session is a 256-bit random token in an HttpOnly, Secure, SameSite=Lax `__Host-` cookie; only its SHA-256 is stored.
State-changing requests must be JSON and, when a browser names an Origin, it must be this site (no cookie-only form posts). The address is PII: never logged,
never in an error. A wrong address and a wrong password get the same answer. Admin routes are enforced twice: here, and again inside the database functions.
"""

import base64
import io
import logging
import re
from datetime import date, timedelta
from typing import Annotated

import pyotp
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from atlas_platform.accounts import keys, links
from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.ads import serving
from atlas_platform.members import passwords

log = logging.getLogger("atlas.members")
COOKIE = "__Host-ga_session"
SESSION_TTL = "30 days"
ADMIN_SESSION_TTL = "8 hours"
MAX_AGE = 30 * 24 * 3600
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_TOKEN_MAX = 128
ISSUER = "Growth Atlas"


def qr_svg(text: str) -> str:
    """The setup URI as an SVG QR code, made here so the secret never goes to a third-party QR service."""
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)


def _open() -> bool:
    import os

    return os.environ.get("MEMBERS_REGISTRATION", "open").lower() != "closed"


def _set_session(resp: Response, raw: str, admin: bool = False) -> None:
    resp.set_cookie(
        COOKIE,
        raw,
        max_age=8 * 3600 if admin else MAX_AGE,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )


def _clear_session(resp: Response) -> None:
    resp.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")


def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    return origin is None or origin == links.base_url()


def _ip(request: Request) -> bytes | None:
    return keys.ip_hash(request.client.host) if request.client else None


def _raw(request: Request) -> str | None:
    raw = request.cookies.get(COOKIE)
    return raw if raw and len(raw) <= _TOKEN_MAX else None


def _user(row) -> dict:
    return {
        "enrol_open": bool(row[7]),
        "id": row[0],
        "email": row[1],
        "name": row[2],
        "role": row[3],
        "mfa_fresh": bool(row[4]),
        "totp_confirmed": bool(row[5]),
        "has_password": bool(row[6]),
    }


def _current(conn, request: Request):
    raw = _raw(request)
    if not raw:
        return None, None
    h = keys.hash_token(raw)
    row = conn.execute("SELECT * FROM members.session_member(%s)", (h,)).fetchone()
    return (_user(row) if row else None), h


class RegisterBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)
    name: str | None = Field(default=None, max_length=80)


class LoginBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)


@router.post("/register", status_code=201)
def register(body: RegisterBody, request: Request) -> Response:
    if not _open():
        return _json({"error": "registration_closed"}, 403)
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    email = body.email.strip()
    if not _EMAIL.match(email):
        return _json({"error": "invalid_email", "message": "Enter a valid email address."}, 422)
    why = passwords.policy_error(email, body.password)
    if why:
        return _json({"error": "weak_password", "message": why}, 422)
    name = (body.name or "").strip() or None
    raw = keys.new_token()
    with account_conn(request) as conn:
        if not conn.execute("SELECT members.register_allowed(%s)", (_ip(request),)).fetchone()[
            0
        ]:  # before the 64 MiB hash: a flood costs one query
            return _json(
                {
                    "error": "rate_limited",
                    "message": "Too many sign-ups from this network. Try again later.",
                },
                429,
                {"Retry-After": "3600"},
            )
        pw = passwords.hash_password(body.password)
        row = conn.execute(
            "SELECT * FROM members.register(%s, %s, %s, %s, %s, %s::interval)",
            (email, name, pw, _ip(request), keys.hash_token(raw), SESSION_TTL),
        ).fetchone()
        result = row[0]
        user = (
            _user(
                conn.execute(
                    "SELECT * FROM members.session_member(%s)", (keys.hash_token(raw),)
                ).fetchone()
            )
            if result == "ok"
            else None
        )
    if result == "limited_ip":
        return _json(
            {
                "error": "rate_limited",
                "message": "Too many sign-ups from this network. Try again later.",
            },
            429,
            {"Retry-After": "3600"},
        )
    if result == "exists":
        return _json(
            {"error": "exists", "message": "This email is already registered. Sign in instead."},
            409,
        )
    resp = _json({"user": user}, 201)
    _set_session(resp, raw)
    return resp


@router.post("/login")
def login(body: LoginBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    email = body.email.strip()
    bad = _json({"error": "invalid_credentials", "message": "Wrong email or password."}, 401)
    if len(email) > 254 or not _EMAIL.match(email):
        passwords.verify_password(None, body.password)  # same cost as a real check
        return bad
    ip = _ip(request)
    raw = keys.new_token()
    with account_conn(request) as conn:
        r = conn.execute("SELECT * FROM members.credentials(%s, %s)", (email, ip)).fetchone()
        result, mid, stored = r[0], r[1], r[2]
        if result in ("locked", "limited_ip"):
            return _json(
                {
                    "error": "rate_limited",
                    "message": "Too many attempts. Wait 15 minutes and try again.",
                },
                429,
                {"Retry-After": "900"},
            )
        ok = passwords.verify_password(stored if result == "ok" else None, body.password)
        if not ok:
            conn.execute("SELECT members.login_failed(%s, %s)", (email, ip))
            return bad
        conn.execute(
            "SELECT members.login_ok(%s, %s, %s, %s, %s::interval, %s::interval)",
            (mid, email, keys.hash_token(raw), ip, SESSION_TTL, ADMIN_SESSION_TTL),
        )
        user = _user(
            conn.execute(
                "SELECT * FROM members.session_member(%s)", (keys.hash_token(raw),)
            ).fetchone()
        )
        if stored and passwords.needs_rehash(stored):
            pass  # ponytail: parameters are fixed today; a rehash-on-login step is added the day they change
    resp = _json({"user": user})
    _set_session(resp, raw, admin=user["role"] in ("admin", "analyst"))
    return resp


@router.post("/logout")
def logout(request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    raw = _raw(request)
    if raw:
        with account_conn(request) as conn:
            conn.execute("SELECT members.logout(%s)", (keys.hash_token(raw),))
    resp = _json({"ok": True})
    _clear_session(resp)
    return resp


@router.get("/me")
def me(request: Request) -> Response:
    with account_conn(request) as conn:
        user, _ = _current(conn, request)
    if not user:
        resp = _json({"user": None}, 401)
        if _raw(request):
            _clear_session(resp)
        return resp
    return _json({"user": user})


class PasswordBody(BaseModel):
    current: str = Field(max_length=1024)
    new: str = Field(max_length=1024)


@router.post("/password")
def change_password(body: PasswordBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    with account_conn(request) as conn:
        user, h = _current(conn, request)
        if not user:
            return _json({"error": "unauthorized"}, 401)
        stored = conn.execute("SELECT members.own_pw_hash(%s)", (h,)).fetchone()[0]
        if not passwords.verify_password(stored, body.current):
            return _json(
                {"error": "invalid_credentials", "message": "Your current password is wrong."}, 403
            )
        why = passwords.policy_error(user["email"], body.new)
        if why:
            return _json({"error": "weak_password", "message": why}, 422)
        conn.execute("SELECT members.set_password(%s, %s)", (h, passwords.hash_password(body.new)))
    return _json({"ok": True})


# ── admin: every route needs a live admin session; the data routes also need a fresh authenticator step-up (checked again in the database)
def _admin(conn, request: Request, need_mfa: bool, write: bool = True):
    """The staff gate. write=True (the default, so a new route fails closed) means a full admin only; write=False also lets the read-only `analyst` role through,
    and is used ONLY by the pure-read console routes and the authenticator enrolment routes. The database re-checks the same rule (members._admin / _admin_ro)."""
    user, h = _current(conn, request)
    if not user:
        return None, None, _json({"error": "unauthorized"}, 401)
    if user["role"] not in (("admin",) if write else ("admin", "analyst")):
        return None, None, _json({"error": "forbidden"}, 403)
    if need_mfa and not user["mfa_fresh"]:
        return (
            None,
            None,
            _json({"error": "step_up_required", "totp_confirmed": user["totp_confirmed"]}, 403),
        )
    return user, h, None


@router.post("/admin/totp/begin")
def totp_begin(request: Request) -> Response:
    """Start authenticator enrolment: only an admin who has not confirmed a code yet, only inside the window the server opened when they were promoted
    (2 hours), and only the session that started it may restart it. The secret is returned ONCE and stays in the database after that."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    with account_conn(request) as conn:
        user, h, err = _admin(conn, request, need_mfa=False, write=False)
        if err:
            return err
        if user["totp_confirmed"]:
            return _json({"error": "already_enrolled"}, 409)
        if not user["enrol_open"]:
            return _json(
                {
                    "error": "enrolment_closed",
                    "message": "Setup is closed. Ask the server owner to open it again.",
                },
                403,
            )
        secret = pyotp.random_base32()
        if not conn.execute(
            "SELECT members.totp_begin(%s, %s)", (h, base64.b32decode(secret).hex())
        ).fetchone()[0]:
            return _json(
                {
                    "error": "enrolment_closed",
                    "message": "Setup is already running in another session, or closed.",
                },
                403,
            )
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=ISSUER)
    return _json({"secret": secret, "uri": uri, "issuer": ISSUER, "qr_svg": qr_svg(uri)})


class CodeBody(BaseModel):
    code: str = Field(min_length=6, max_length=8)


@router.post("/admin/totp/verify")
def totp_verify(body: CodeBody, request: Request) -> Response:
    """The code is checked INSIDE the database (RFC 6238); the API never reads the secret. A code works once; five wrong ones block 15 minutes."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=False, write=False)
        if err:
            return err
        result = conn.execute(
            "SELECT members.totp_verify(%s, %s)", (h, re.sub(r"\s", "", body.code))
        ).fetchone()[0]
        if result == "limited":
            return _json(
                {"error": "rate_limited", "message": "Too many wrong codes. Wait 15 minutes."},
                429,
                {"Retry-After": "900"},
            )
        if result != "ok":
            return _json(
                {
                    "error": "invalid_code",
                    "message": "That code is not right, or it was already used.",
                },
                401,
            )
        fresh = _user(conn.execute("SELECT * FROM members.session_member(%s)", (h,)).fetchone())
    return _json({"user": fresh})


@router.get("/gate/admin")
def gate_admin(request: Request) -> Response:
    """The proxy asks this before it lets a request reach the admin portal (Caddy forward_auth): 204 only for a signed-in admin with a fresh authenticator code,
    else 401 or 403. It reads the same cookie the browser sends; nothing is returned but the status."""
    with account_conn(request) as conn:
        user, _ = _current(conn, request)
    if not user:
        return Response(status_code=401, headers={"Cache-Control": "no-store"})
    if user["role"] != "admin" or not user["mfa_fresh"]:
        return Response(status_code=403, headers={"Cache-Control": "no-store"})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/admin/overview")
def admin_overview(request: Request) -> Response:
    """Live numbers for the console dashboard: members, traffic, data freshness and imports, advertisers. Admin + a fresh authenticator code, re-checked in the database."""
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        data = conn.execute("SELECT members.admin_overview(%s)", (h,)).fetchone()[0]
    return _json(data)


@router.get("/admin/data-coverage")
def admin_data_coverage(request: Request) -> Response:
    """Every delivered table and what it became (read by a merge, planned, or not a block, with the reason), from the coverage ledger. Table names and counts only."""
    from atlas_platform.intake.coverage import disposition

    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        tables = conn.execute("SELECT members.admin_data_tables(%s)", (h,)).fetchone()[0]
    groups: dict[str, dict] = {}
    for t in tables:
        d = disposition(t["table"])
        g = groups.setdefault(d[0] if d else "NO DISPOSITION", {"group": d[0] if d else "NO DISPOSITION", "status": d[1] if d else "none", "where": d[2] if d else "map it in intake/coverage.py", "tables": 0, "rows": 0})
        g["tables"] += 1
        g["rows"] += int(t["rows"] or 0)
    order = {"none": 0, "planned": 1, "not_a_block": 2, "read": 3}
    return _json({"groups": sorted(groups.values(), key=lambda g: (order.get(g["status"], 9), g["group"])), "tables": len(tables)})


@router.get("/admin/users")
def admin_users(request: Request) -> Response:
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        rows = conn.execute("SELECT * FROM members.admin_list(%s)", (h,)).fetchall()
    return _json(
        {
            "users": [
                {
                    "id": r[0],
                    "email": r[1],
                    "name": r[2],
                    "role": r[3],
                    "status": r[4],
                    "created_at": r[5].isoformat(),
                    "last_login_at": r[6].isoformat() if r[6] else None,
                    "totp_confirmed": r[7],
                }
                for r in rows
            ]
        }
    )


class RoleBody(BaseModel):
    role: Annotated[str, Field(pattern="^(member|advertiser|analyst|admin)$")]


class StatusBody(BaseModel):
    status: Annotated[str, Field(pattern="^(active|disabled)$")]


@router.post("/admin/users/{member_id}/role")
def admin_role(member_id: int, body: RoleBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        if body.role == "advertiser":  # invite only: bound to one advertiser on the server (cli_bind_advertiser), never by a form
            return _json({"error": "invited_only", "message": "Advertiser accounts are created by invitation only: they are bound to one advertiser on the server."}, 409)
        done = conn.execute(
            "SELECT members.admin_set_role(%s, %s, %s)", (h, member_id, body.role)
        ).fetchone()[0]
    return (
        _json({"ok": True})
        if done
        else _json(
            {
                "error": "not_changed",
                "message": "Not changed: you cannot change your own role or demote the last admin.",
            },
            409,
        )
    )


@router.post("/admin/users/{member_id}/status")
def admin_status(member_id: int, body: StatusBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        done = conn.execute(
            "SELECT members.admin_set_status(%s, %s, %s)", (h, member_id, body.status)
        ).fetchone()[0]
    return (
        _json({"ok": True})
        if done
        else _json(
            {"error": "not_changed", "message": "Not changed: you cannot disable yourself."}, 409
        )
    )


@router.get("/admin/audit")
def admin_audit(request: Request) -> Response:
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        rows = conn.execute("SELECT * FROM members.admin_audit(%s, 100)", (h,)).fetchall()
    return _json(
        {
            "events": [
                {
                    "at": r[0].isoformat(),
                    "actor": r[1],
                    "action": r[2],
                    "target": r[3],
                    "detail": r[4],
                }
                for r in rows
            ]
        }
    )


# ── step 2 of the console sign-in: read-only pilot-ads views for admins (admin + fresh step-up, re-checked in the database). Aggregates and advertiser names only.
PILOT_DEFAULT_DAYS = 28
PILOT_MAX_DAYS = 366
_PILOT_SUMS = ("eligible", "served", "viewable", "opens", "form_starts", "verified_leads")


@router.get("/admin/pilot/gate")
def admin_pilot_gate(request: Request) -> Response:
    """The launch-gate checklist (same three checks as ads/launch_gate.py): value, need, ok."""
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        checks = conn.execute("SELECT members.admin_pilot_gate(%s)", (h,)).fetchone()[0]
    for c in checks:
        c["ok"] = c["value"] >= c["need"]
    return _json({"checks": checks, "ready": all(c["ok"] for c in checks)})


@router.get("/admin/pilot/bookings")
def admin_pilot_bookings(request: Request) -> Response:
    """Newest 200 placements and the live booking holds. Read-only."""
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        data = conn.execute("SELECT members.admin_pilot_bookings(%s)", (h,)).fetchone()[0]
    return _json(data)


@router.get("/admin/pilot/funnels")
def admin_pilot_funnels(request: Request) -> Response:
    """Funnel counts per placement for IST days `from`..`to` (default: the last 28 days, at most 366), with per-advertiser totals."""
    qs = request.query_params
    try:
        to = date.fromisoformat(qs["to"]) if qs.get("to") else serving.today_ist()
        frm = date.fromisoformat(qs["from"]) if qs.get("from") else to - timedelta(days=PILOT_DEFAULT_DAYS - 1)
    except ValueError:
        return _json({"error": "bad_range", "message": "Dates must look like 2027-01-31."}, 400)
    if frm > to or (to - frm).days >= PILOT_MAX_DAYS:
        return _json({"error": "bad_range", "message": f"Choose a range of 1 to {PILOT_MAX_DAYS} days."}, 400)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        rows = conn.execute("SELECT members.admin_pilot_funnel(%s, %s, %s)", (h, frm, to)).fetchone()[0]
    totals: dict[str, dict] = {}
    for r in rows:
        t = totals.setdefault(r["advertiser"], {"advertiser": r["advertiser"], **dict.fromkeys(_PILOT_SUMS, 0)})
        for k in _PILOT_SUMS:
            t[k] += int(r[k])
    return _json({"from": frm.isoformat(), "to": to.isoformat(), "rows": rows, "totals": sorted(totals.values(), key=lambda t: t["advertiser"])})


# ── advertiser members: the advertiser id comes from the session in the database, never from the request
def _advertiser(conn, request: Request):
    """(advertiser_id, session hash, error response). 401 without a session, 403 unless the member is an advertiser bound to an active advertiser."""
    user, h = _current(conn, request)
    if not user:
        return None, None, _json({"error": "unauthorized"}, 401)
    adv = conn.execute("SELECT members.my_advertiser(%s)", (h,)).fetchone()[0] if user["role"] == "advertiser" else None
    if adv is None:
        return None, None, _json({"error": "forbidden"}, 403)
    return adv, h, None


@router.get("/advertiser/summary")
def advertiser_summary(request: Request) -> Response:
    """The signed-in advertiser's own numbers (creatives by state, live placements, leads). Takes no advertiser id."""
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        data = conn.execute("SELECT members.advertiser_summary(%s)", (h,)).fetchone()[0]
    return _json(data)
