"""Console single sign-in, steps 3 and 4: advertiser lead/creative views and admin writes, all under /api/v1/auth.

Every route takes the visitor's session cookie and nothing else for identity: the advertiser id is read from the session in the database
(never a parameter) and admin routes need a live admin session with a step-up under 30 minutes old, re-checked in each SQL function.
Every state-changing route needs a same-origin request (the Origin header, when present, must be this site) and a JSON body; admin writes are
recorded in members.admin_write_log (append-only). Nothing here logs an address, a token or a note.
"""

import re
import time
from collections import deque
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from atlas_platform import guard
from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.importer import ImportFailed, _check_mapping
from atlas_platform.members.api import COOKIE, _admin, _advertiser, _same_origin

router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)
LEAD_STATUSES = "^(new|contacted|site_visit|won|lost)$"
_SOURCE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


WRITE_LIMIT = 30  # writes per session per minute
_WINDOW = 60.0
_writes: dict[str, deque[float]] = {}


_ip_writes: dict[str, deque[float]] = {}


def _ip_allowed(request: Request, now: float | None = None) -> bool:
    """Per-client-address cap (3 x the session cap) so rotating the cookie value does not buy a fresh bucket."""
    key = request.client.host if request.client else "-"
    t = time.monotonic() if now is None else now
    q = _ip_writes.setdefault(key, deque())
    while q and t - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= WRITE_LIMIT * 3:
        return False
    q.append(t)
    if len(_ip_writes) > 5000:
        for k in [k for k, v in _ip_writes.items() if not v or t - v[-1] > _WINDOW]:
            del _ip_writes[k]
    return True


def _write_allowed(request: Request, now: float | None = None) -> bool:
    """Sliding-window cap on state-changing console routes, keyed by the session cookie (no address is stored).

    ponytail: per-process memory, so N workers allow N x WRITE_LIMIT; fine for one API worker and a human-scale console. Move to a
    members.* ledger like the sign-in limits if the API ever runs several workers.
    """
    if not _ip_allowed(request, now):
        return False
    key = request.cookies.get(COOKIE) or (request.client.host if request.client else "-")
    t = time.monotonic() if now is None else now
    q = _writes.setdefault(key, deque())
    while q and t - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= WRITE_LIMIT:
        return False
    q.append(t)
    if len(_writes) > 5000:  # drop idle keys so the map cannot grow without bound
        for k in [k for k, v in _writes.items() if not v or t - v[-1] > _WINDOW]:
            del _writes[k]
    return True


def _limited() -> Response:
    return _json(
        {"error": "rate_limited", "message": "Too many changes. Wait a minute."},
        429,
        {"Retry-After": "60"},
    )


class LeadBody(BaseModel):
    status: Annotated[str, Field(pattern=LEAD_STATUSES)]
    notes: str = Field(default="", max_length=2000)
    follow_up: date | None = None


class MappingBody(BaseModel):
    mapping: dict[str, str] = Field(max_length=80)


@router.get("/advertiser/leads")
def advertiser_leads(request: Request) -> Response:
    """The signed-in advertiser's own leads (newest 500). Takes no advertiser id."""
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = conn.execute("SELECT members.advertiser_leads(%s)", (h,)).fetchone()[0]
    return _json({"leads": rows})


@router.post("/advertiser/leads/{lead_id}")
def advertiser_lead_update(lead_id: int, body: LeadBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        done = conn.execute(
            "SELECT members.advertiser_lead_update(%s, %s, %s, %s, %s)",
            (h, lead_id, body.status, body.notes.strip(), body.follow_up),
        ).fetchone()[0]
    return (
        _json({"ok": True})
        if done
        else _json({"error": "not_found", "message": "Lead not found."}, 404)
    )


@router.get("/advertiser/creatives")
def advertiser_creatives(request: Request) -> Response:
    """The signed-in advertiser's own creatives and their review state. Read-only; the builder is still the advertiser portal."""
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = conn.execute("SELECT members.advertiser_creatives(%s)", (h,)).fetchone()[0]
    return _json({"creatives": rows})


def _resolve_source(request: Request, shown: str) -> str:
    """A source as the sources page shows it (a Source label, which can hold a space) back to its registry id; anything else is unchanged."""
    from atlas_platform.members.console_admin_read import (  # local: that module is imported after this one
        _source_ids,
        mask,
    )

    return next((i for i in _source_ids(request) if mask(i) == shown), shown)


def _mask(value: str) -> str:
    """Listing-site names never leave a console reply: a registry id is shown as its Source label."""
    from atlas_platform.members.console_admin_read import (
        mask,  # local: that module is imported after this one
    )

    return mask(value)


# ── admin writes (step 4)
@router.get("/admin/sources/{source_id}/mapping")
def admin_source_mapping(source_id: str, request: Request) -> Response:
    source_id = _resolve_source(request, source_id)
    if not _SOURCE_ID.fullmatch(source_id):
        return _json({"error": "bad_source"}, 400)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        data = conn.execute(
            "SELECT members.admin_source_mapping(%s, %s)", (h, source_id)
        ).fetchone()[0]
    return (
        _json({"source_id": _mask(source_id), "mapping": data})
        if data is not None
        else _json({"error": "unknown_source"}, 404)
    )


@router.post("/admin/sources/{source_id}/mapping")
def admin_set_source_mapping(source_id: str, body: MappingBody, request: Request) -> Response:
    """Save a source's column mapping: same contact-column rules as the old admin, then the audited database write."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    source_id = _resolve_source(request, source_id)
    if not _SOURCE_ID.fullmatch(source_id):
        return _json({"error": "bad_source"}, 400)
    mapping = {k.strip(): v.strip() for k, v in body.mapping.items()}
    problem = _mapping_problem(mapping)
    if problem:
        return _json({"error": "bad_mapping", "message": problem}, 400)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        done = conn.execute(
            "SELECT members.admin_set_source_mapping(%s, %s, %s)", (h, source_id, Jsonb(mapping))
        ).fetchone()[0]
    return _json({"ok": True}) if done else _json({"error": "unknown_source"}, 404)


@router.get("/admin/writes")
def admin_writes(request: Request) -> Response:
    """The newest admin writes (who, route, target, counts). Read-only."""
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        rows = conn.execute("SELECT * FROM members.admin_write_log_list(%s, 100)", (h,)).fetchall()
    return _json(
        {
            "writes": [
                {
                    "at": r[0].isoformat(),
                    "actor": r[1],
                    "route": r[2],
                    "target": _mask(r[3]),
                    "detail": r[4],
                }
                for r in rows
            ]
        }
    )


def _mapping_problem(mapping: dict[str, str]) -> str | None:
    if "source_key" not in mapping:
        return "a mapping needs a source_key line (our field = file column)"
    if any(not k or not c for k, c in mapping.items()):
        return "every line must be 'our_field=file column'"
    if flagged := guard.contact_columns(mapping):
        return f"column {flagged[0]!r} looks like contact data and cannot be mapped (contact_column_mapped)"
    try:
        _check_mapping(mapping)
    except ImportFailed as exc:
        return str(exc)
    return None
