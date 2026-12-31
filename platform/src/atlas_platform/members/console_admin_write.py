"""Console admin writes that run the Python importer / publish / locality / ads code (parity slice B), under /api/v1/auth.

The old admin service ran these on per-admin DB roles. Here every write follows one path:
  same-origin -> rate limit -> live admin session with a fresh step-up (public connection, members._admin) -> a transaction on the OPS connection
  (CONSOLE_OPS_DSN, role atlas_console_ops; unset or unreachable => 503) whose FIRST statement is members.ops_authorize(), which re-checks the
  admin + step-up in the database and writes members.admin_write_log in the same transaction -> the old code runs with operator "member:<id>".
A refused or failed write rolls back, audit row included; a ledgered import failure commits (its row is evidence). Contact reveal needs no ops
connection: members.admin_reveal_contact runs on the public connection. No contact value, address, token or free-text note is ever logged or
put in the audit detail. Uploads: raw CSV body (not multipart) so the byte cap is enforced while streaming, before anything is buffered.
"""

import logging
import os
import re
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import unquote
from uuid import UUID

import psycopg
from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from atlas_platform import gujrera, importer, locality, publish
from atlas_platform.accounts import keys
from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.ads import assets, booking, onboard
from atlas_platform.importer import ImportFailed
from atlas_platform.members.api import COOKIE, _admin, _same_origin
from atlas_platform.members.console_admin_read import _source_ids, mask
from atlas_platform.members.console_api import _limited, _write_allowed
from atlas_platform.members.console_invite import issue_invite

log = logging.getLogger("atlas.console_ops")
router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)

OPS_DSN_ENV = "CONSOLE_OPS_DSN"
OPS_SLOTS = 2  # concurrent ops connections; a third caller waits 2 s, then gets 503
OPS_OPTIONS = (
    "-c statement_timeout=60000 -c lock_timeout=10000 -c idle_in_transaction_session_timeout=300000"
)
REFRESH_LOCK = 7_261_125  # the same advisory lock the old admin used: one publish at a time
TRANSFORMS = {
    "gujrera": gujrera.transform
}  # sources whose rows need their own transform (as the old admin)
UPLOAD_HEADROOM = (
    1024 * 1024
)  # an upload is read no further than the importer limit + this (the old admin's value)
MIN_EVIDENCE_CHARS = 5
CSV_TYPES = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "text/plain",
    "application/octet-stream",
}
_SOURCE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_FILENAME = re.compile(r"^[^/\\\x00-\x1f]{1,120}\.csv$", re.IGNORECASE)
_NOT_TEXT_PREFIXES = (
    b"PK\x03\x04",
    b"%PDF",
    b"MZ",
    b"\x7fELF",
    b"\x89PNG",
    b"GIF8",
    b"\xff\xd8\xff",
    b"Rar!",
    b"\x1f\x8b",
)
_slots = threading.BoundedSemaphore(OPS_SLOTS)


class OpsUnavailable(Exception):
    """The ops connection is not configured, busy or unreachable."""


class _Refused(Exception):
    """A refused request: the ops transaction rolls back (audit row included) and the caller gets this status and message."""

    def __init__(self, status: int, error: str, message: str):
        super().__init__(error)
        self.status, self.error, self.message = status, error, message


@contextmanager
def ops_connection() -> Iterator[psycopg.Connection]:
    """One short-lived transaction on the ops role. Commits on a normal exit, rolls back on any exception. Tests replace this."""
    dsn = os.environ.get(OPS_DSN_ENV, "")
    if not dsn:
        raise OpsUnavailable("not configured")
    if not _slots.acquire(timeout=2.0):
        raise OpsUnavailable("busy")
    try:
        try:
            conn = psycopg.connect(dsn, autocommit=False, connect_timeout=5, options=OPS_OPTIONS)
        except psycopg.OperationalError as exc:
            log.error(
                "console ops connection failed: %s", type(exc).__name__
            )  # class only, never the message
            raise OpsUnavailable("unreachable") from exc
        with conn:
            yield conn
    finally:
        _slots.release()


# ── contact reveal is stricter than other writes: a short window, keyed by session
REVEAL_LIMIT = 10  # reveals per session per minute
_reveals: dict[str, deque[float]] = {}


def _reveal_allowed(request: Request, now: float | None = None) -> bool:
    key = request.cookies.get(COOKIE) or (request.client.host if request.client else "-")
    t = time.monotonic() if now is None else now
    q = _reveals.setdefault(key, deque())
    while q and t - q[0] > 60.0:
        q.popleft()
    if len(q) >= REVEAL_LIMIT:
        return False
    q.append(t)
    if len(_reveals) > 2000:
        for k in [k for k, v in _reveals.items() if not v or t - v[-1] > 60.0]:
            del _reveals[k]
    return True


# ── the shared path
def _gate(request: Request, strict_origin: bool = False):
    """(admin user, session hash, error response). strict_origin: a missing Origin header is refused too (the upload is not JSON)."""
    if not _same_origin(request) or (strict_origin and request.headers.get("origin") is None):
        return None, None, _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return None, None, _limited()
    with account_conn(request) as conn:
        return _admin(conn, request, need_mfa=True)


def _label(actor: int) -> str:
    return f"member:{actor}"


def _execute(
    h: bytes,
    route: str,
    target: str,
    detail: dict,
    work: Callable[[psycopg.Connection, int], Response],
) -> Response:
    """Run `work(ops_conn, actor_member_id)` in one authorized, audited ops transaction."""
    try:
        with ops_connection() as ops:
            actor = ops.execute(
                "SELECT members.ops_authorize(%s, %s, %s, %s)",
                (h, route, target[:200], Jsonb(detail)),
            ).fetchone()[0]
            ops.execute("SELECT set_config('atlas.pii_key', %s, true)", (keys.pii_key(),))
            return work(ops, actor)
    except _Refused as exc:
        return _json({"error": exc.error, "message": exc.message}, exc.status)
    except OpsUnavailable:
        return _json(
            {"error": "ops_unavailable", "message": "Admin writes are not available right now."},
            503,
        )
    except (
        psycopg.errors.QueryCanceled,
        psycopg.errors.LockNotAvailable,
        psycopg.errors.AdminShutdown,
    ):
        return _json(
            {"error": "busy", "message": "The database is busy. Try again in a minute."}, 503
        )


# ── public refresh (the old admin's refresh_public, in the caller's transaction)
def _refresh(conn: psycopg.Connection, actor: int) -> str:
    """Recompute the public pages now. A failure is recorded on the run and the work already done (incl. suppression) stays: fail closed."""
    run_id = conn.execute(
        "INSERT INTO publish_run(requested_by) VALUES (%s) RETURNING id", (_label(actor),)
    ).fetchone()[0]
    try:
        with conn.transaction():  # a savepoint: a failed publish undoes only itself
            if not conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (REFRESH_LOCK,)).fetchone()[
                0
            ]:
                raise RuntimeError("another refresh is running")
            rep = publish.publish(conn)
            conn.execute(
                "UPDATE publish_run SET status='done', finished_at=now(), changed_pages=%s WHERE id=%s",
                (len(rep.changed_pages), run_id),
            )
        return "done"
    except Exception as exc:  # noqa: BLE001 - any refresh failure must fail closed, never raise
        log.error("public refresh failed: %s", type(exc).__name__)
        conn.execute(
            "UPDATE publish_run SET status='failed', finished_at=now(), reason=%s WHERE id=%s",
            (type(exc).__name__, run_id),
        )
        return "failed"


class Empty(BaseModel):
    """Every state-changing route needs a JSON body, even an empty one: a cross-site form post cannot send it."""


# ── refresh
@router.post("/admin/refresh")
def admin_refresh(_body: Empty, request: Request) -> Response:
    _, h, err = _gate(request)
    if err:
        return err
    return _execute(
        h,
        "POST /admin/data/refresh",
        "public",
        {},
        lambda ops, actor: _json({"ok": True, "refresh": _refresh(ops, actor)}),
    )


# ── source on/off (suppression in the same transaction as the switch)
class SwitchBody(BaseModel):
    value: Literal["on", "off"]


def _resolve_source(request: Request, shown: str) -> str:
    """A source as the page shows it (a Source label, which can hold a space) back to its registry id; anything else is returned unchanged."""
    return next((i for i in _source_ids(request) if mask(i) == shown), shown)


@router.post("/admin/sources/{source_id}/enabled")
def admin_source_enabled(source_id: str, body: SwitchBody, request: Request) -> Response:
    _, h, err = _gate(request)
    if err:
        return err
    # the console shows "Source A/B", never a listing-site name: turn a shown label back into the registry id (admin-checked read)
    source_id = _resolve_source(request, source_id)
    if not _SOURCE_ID.fullmatch(source_id):
        return _json({"error": "bad_source"}, 400)

    def work(ops: psycopg.Connection, actor: int) -> Response:
        if (
            ops.execute(
                "SELECT 1 FROM source_registry WHERE id=%s FOR UPDATE", (source_id,)
            ).fetchone()
            is None
        ):
            raise _Refused(404, "unknown_source", "Unknown source.")
        if body.value == "off":
            publish.suppress_for_source(
                ops, source_id
            )  # one transaction: never switched off without the suppression
        ops.execute(
            "UPDATE source_registry SET enabled=%s WHERE id=%s", (body.value == "on", source_id)
        )
        return _json(
            {"ok": True, "enabled": body.value == "on", "refresh": _refresh(ops, actor)}
        )  # public pages must reflect it now

    return _execute(h, "POST /admin/data/sources/enabled", source_id, {"enabled": body.value}, work)


# ── locality review
class ResolveBody(BaseModel):
    raw_name: str = Field(min_length=1, max_length=300)
    action: Literal["assign", "reject"]
    city_area_id: int | None = None
    locality_name: str = Field(default="", max_length=200)
    alias: str = Field(default="", max_length=300)


def _assign_alias(
    conn: psycopg.Connection, city_id: int | None, spaced: str, locality_name: str
) -> int:
    """Point an alias at a locality of this city, then attach the entities it now matches (the old admin's assign_alias)."""
    if city_id is None or not spaced:
        raise _Refused(400, "bad_request", "Assigning needs a city and a usable alias.")
    target = conn.execute(
        "SELECT id FROM area WHERE level='locality' AND parent_id=%s AND lower(btrim(name)) = lower(btrim(%s))",
        (city_id, locality_name),
    ).fetchone()
    if target is None:
        raise _Refused(400, "bad_request", "No locality with that name in that city.")
    clash = conn.execute(
        "SELECT area_id FROM locality_alias WHERE city_area_id=%s AND alias_spaced=%s",
        (city_id, spaced),
    ).fetchone()
    if clash and clash[0] != target[0]:
        raise _Refused(409, "alias_conflict", "That alias already points at another locality.")
    conn.execute(
        "INSERT INTO locality_alias(city_area_id, alias_spaced, alias_norm, area_id) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        (city_id, spaced, spaced.replace(" ", ""), target[0]),
    )
    publish.suppress_areas(conn, [target[0]])
    return locality.rematch_entities(conn, city_id)


@router.post("/admin/review/resolve")
def admin_review_resolve(body: ResolveBody, request: Request) -> Response:
    _, h, err = _gate(request)
    if err:
        return err
    spaced = " ".join(locality.tokens(body.alias or body.raw_name))

    def work(ops: psycopg.Connection, actor: int) -> Response:
        attached = 0
        if body.action == "reject":
            ops.execute(
                "INSERT INTO locality_reject(city_area_id, alias_spaced, rejected_by) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (body.city_area_id, " ".join(locality.tokens(body.raw_name)), _label(actor)),
            )
        else:
            attached = _assign_alias(ops, body.city_area_id, spaced, body.locality_name)
        ops.execute(
            "DELETE FROM locality_review WHERE raw_name=%s AND city_area_id IS NOT DISTINCT FROM %s",
            (body.raw_name.strip()[:300], body.city_area_id),
        )
        out: dict = {"ok": True, "attached": attached}
        if body.action == "assign":
            out["refresh"] = _refresh(ops, actor)
        return _json(out)

    return _execute(
        h,
        "POST /admin/data/review/resolve",
        f"city:{body.city_area_id}",
        {"action": body.action},
        work,
    )


# ── import commit / rollback (idempotent: the ledger row is locked and its state checked before anything changes)
def _batch_action(
    request: Request,
    batch_id: UUID,
    verb: str,
    allowed: tuple[str, ...],
    run: Callable[[psycopg.Connection, UUID], object],
) -> Response:
    _, h, err = _gate(request)
    if err:
        return err

    def work(ops: psycopg.Connection, actor: int) -> Response:
        row = ops.execute(
            "SELECT source_id, outcome FROM import_ledger WHERE batch_id=%s FOR UPDATE", (batch_id,)
        ).fetchone()
        if row is None:
            raise _Refused(404, "unknown_batch", "Unknown batch.")
        if row[1] not in allowed:  # a second click, or a double submit: nothing is applied twice
            raise _Refused(
                409, "wrong_state", f"This batch cannot be {verb}ed now (state: {row[1]})."
            )
        if row[0]:
            publish.suppress_for_source(ops, row[0])  # before the change, same transaction
        try:
            run(ops, batch_id)
        except ImportFailed as exc:
            raise _Refused(409, "import_failed", str(exc)) from exc
        outcome = ops.execute(
            "SELECT outcome FROM import_ledger WHERE batch_id=%s", (batch_id,)
        ).fetchone()[0]
        return _json({"ok": True, "outcome": outcome, "refresh": _refresh(ops, actor)})

    return _execute(h, f"POST /admin/data/imports/{verb}", str(batch_id), {}, work)


@router.post("/admin/imports/{batch_id}/commit")
def admin_import_commit(batch_id: UUID, _body: Empty, request: Request) -> Response:
    return _batch_action(request, batch_id, "commit", ("staged",), importer.commit)


@router.post("/admin/imports/{batch_id}/rollback")
def admin_import_rollback(batch_id: UUID, _body: Empty, request: Request) -> Response:
    return _batch_action(request, batch_id, "rollback", ("committed", "blocked"), importer.rollback)


# ── import upload
def _provenance(date_known: str, as_of: str, evidence: str) -> tuple[date, dict]:
    today = importer.today_ist()
    if date_known == "yes":  # the source's own collection date is known and evidenced
        try:
            as_of_date = date.fromisoformat(as_of)
        except ValueError as exc:
            raise _Refused(400, "bad_date", "Give the collection date (YYYY-MM-DD).") from exc
        if as_of_date > today:
            raise _Refused(
                400, "bad_date", f"The collection date cannot be in the future (today is {today})."
            )
        if len(evidence.strip()) < MIN_EVIDENCE_CHARS:
            raise _Refused(
                400, "bad_evidence", "Say how the collection date is known (evidence note)."
            )
        return as_of_date, {
            "date_basis": "source_observed",
            "acquired_at": today,
            "evidence_note": evidence.strip(),
        }
    return today, {
        "date_basis": "acquired_only",
        "acquired_at": today,
    }  # an undated file seeds levels only, never freshness


def _csv_problem(data: bytes) -> str | None:
    """A cheap content allowlist: UTF-8 text with no NUL bytes that is not a known binary or markup format. The importer does the real parse."""
    if not data.strip():
        return "The file is empty."
    if data.startswith(_NOT_TEXT_PREFIXES) or data.lstrip()[:1] == b"<" or b"\x00" in data:
        return "This does not look like a CSV text file."
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "The file must be UTF-8 text (save the sheet as CSV UTF-8)."
    return None


async def _read_capped(request: Request, cap: int) -> bytes | None:
    """The request body, or None once it is larger than `cap` bytes: counted as it streams, never buffered past the cap."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > cap:
        return None
    parts: list[bytes] = []
    seen = 0
    async for chunk in request.stream():
        seen += len(chunk)
        if seen > cap:
            return None
        parts.append(chunk)
    return b"".join(parts)


@router.post("/admin/imports")
async def admin_import_upload(request: Request) -> Response:
    """Stage a CSV for a source that has a saved mapping. Query: source_id, date_known (yes|no), as_of. Headers: X-Import-Filename (must end
    .csv), X-Import-Evidence (URL-encoded). Body: the raw CSV. The mapping, contact-column rule and limits are the importer's, as before."""
    _, h, err = await run_in_threadpool(_gate, request, True)
    if err:
        return err
    q = request.query_params
    source_id, date_known, as_of = (
        q.get("source_id", ""),
        q.get("date_known", "no"),
        q.get("as_of", ""),
    )
    source_id = await run_in_threadpool(_resolve_source, request, source_id)
    evidence = unquote(request.headers.get("x-import-evidence", ""))[:300]
    name = unquote(request.headers.get("x-import-filename", ""))
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if not _SOURCE_ID.fullmatch(source_id) or date_known not in ("yes", "no"):
        return _json({"error": "bad_request", "message": "Choose a source."}, 400)
    if not _FILENAME.fullmatch(name):
        return _json({"error": "bad_file", "message": "Only .csv files can be imported."}, 415)
    if ctype not in CSV_TYPES:
        return _json({"error": "bad_file", "message": "Only CSV files can be imported."}, 415)
    try:
        as_of_date, prov = _provenance(date_known, as_of, evidence)
    except _Refused as exc:
        return _json({"error": exc.error, "message": exc.message}, exc.status)
    max_bytes, _rows = importer.limits()
    data = await _read_capped(
        request, max_bytes + UPLOAD_HEADROOM
    )  # above this: refused unread (the importer ledgers anything between)
    if data is None:
        return _json({"error": "too_large", "limit_bytes": max_bytes}, 413)
    if problem := _csv_problem(data):
        return _json({"error": "bad_file", "message": problem}, 415)
    return await run_in_threadpool(_stage_upload, h, source_id, as_of_date, prov, data, date_known)


def _stage_upload(
    h: bytes, source_id: str, as_of_date: date, prov: dict, data: bytes, date_known: str
) -> Response:
    def work(ops: psycopg.Connection, actor: int) -> Response:
        row = ops.execute(
            "SELECT routes->'mapping' FROM source_registry WHERE id=%s", (source_id,)
        ).fetchone()
        if row is None or row[0] is None:
            raise _Refused(400, "no_mapping", "This source has no saved mapping.")
        with tempfile.TemporaryDirectory(
            prefix="atlas-upload-"
        ) as tmp:  # private scratch (0700), a fixed name, removed on exit
            path = Path(tmp) / "upload.csv"
            path.write_bytes(data)
            try:
                rep = importer.stage(
                    ops,
                    path,
                    source_id,
                    row[0],
                    as_of_date,
                    _label(actor),
                    transform=TRANSFORMS.get(source_id),
                    **prov,
                )
            except (
                ImportFailed
            ) as exc:  # the failed attempt is ledgered; keep it (this transaction commits)
                return _json({"error": "import_failed", "message": str(exc)}, 422)
        return _json(
            {
                "ok": True,
                "batch_id": str(rep.batch_id),
                "rows_in": rep.rows_in,
                "blocked_reason": rep.blocked_reason,
            }
        )

    detail = {"date_known": date_known, "bytes": len(data), "as_of": as_of_date.isoformat()}
    return _execute(h, "POST /admin/data/imports", source_id, detail, work)


# ── contact reveal (public connection; no ops role)
class RevealBody(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


@router.post("/admin/contacts/{contact_id}/reveal")
def admin_reveal_contact(contact_id: int, body: RevealBody, request: Request) -> Response:
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request) or not _reveal_allowed(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        if not body.reason.strip():
            return _json(
                {"error": "reason_required", "message": "A reason is required to read a contact."},
                400,
            )
        value = conn.execute(
            "SELECT members.admin_reveal_contact(%s, %s, %s)", (h, contact_id, body.reason)
        ).fetchone()[0]
    return (
        _json({"value": value})
        if value is not None
        else _json({"error": "unknown_contact", "message": "Unknown contact."}, 404)
    )


# ── pilot writes: advertisers, creative review, bookings
class AdvertiserBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["project", "broker"]
    email: str = Field(min_length=3, max_length=254)


class VerifyBody(BaseModel):
    confirm: bool = False


class RejectBody(BaseModel):
    reason: str = Field(default="", max_length=500)


class BookBody(BaseModel):
    ad_id: int
    page: str = Field(min_length=1, max_length=200)
    start: date
    lane: int = Field(default=0, ge=0, le=32767)
    weeks: int = Field(default=1, ge=1, le=26)


@router.post("/admin/pilot/advertisers")
def admin_pilot_onboard(body: AdvertiserBody, request: Request) -> Response:
    """Create an advertiser and a CONSOLE invite for its owner. The one-time link (/account/accept-invite?token=...) is in this response only; the audit
    rows hold the kind and the advertiser number, never the token or the address. The old portal's invite is no longer handed out."""
    _, h, err = _gate(request)
    if err:
        return err
    created: dict[str, int] = {}

    def work(ops: psycopg.Connection, actor: int) -> Response:
        try:
            adv_id, _legacy_token = onboard.onboard_advertiser(
                ops, name=body.name, kind=body.kind, email=body.email, actor=_label(actor)
            )
        except onboard.OnboardError as exc:
            raise _Refused(400, "bad_request", str(exc)) from exc
        created["id"] = adv_id
        return _json({"ok": True, "advertiser_id": adv_id})

    resp = _execute(h, "POST /admin/pilot/advertisers", "new", {"kind": body.kind}, work)
    if resp.status_code != 200 or "id" not in created:
        return resp
    url = issue_invite(
        request, h, created["id"], body.email
    )  # a second, audited transaction on the public connection
    if url is None:
        return _json(
            {
                "error": "invite_failed",
                "advertiser_id": created["id"],
                "message": "The advertiser was created but the invite could not be issued. Issue a new invite for this advertiser.",
            },
            502,
        )
    return _json({"ok": True, "advertiser_id": created["id"], "invite_url": url})


def _creative_action(
    request: Request,
    ad_id: int,
    verb: str,
    run: Callable[[psycopg.Connection, int], None],
    pre: Response | None = None,
) -> Response:
    if pre is not None:
        return pre
    _, h, err = _gate(request)
    if err:
        return err

    def work(ops: psycopg.Connection, actor: int) -> Response:
        try:
            run(ops, actor)
        except onboard.ApprovalBlocked as exc:  # the database rules (verification, QR, banned claims) refuse: shown, nothing changes
            raise _Refused(409, "blocked", str(exc)) from exc
        except assets.AssetConfigError as exc:
            log.error("creative approval needs the asset directory: %s", type(exc).__name__)
            raise _Refused(
                503, "assets_unavailable", "Creative images are not available to the API right now."
            ) from exc
        return _json({"ok": True})

    return _execute(h, f"POST /admin/pilot/creatives/{verb}", f"ad:{ad_id}", {}, work)


@router.post("/admin/pilot/creatives/{ad_id}/verify-agent")
def admin_pilot_verify_agent(ad_id: int, body: VerifyBody, request: Request) -> Response:
    pre = (
        None
        if body.confirm
        else _json(
            {
                "error": "confirm_required",
                "message": "Confirm that you checked the RERA agent number.",
            },
            400,
        )
    )
    return _creative_action(
        request,
        ad_id,
        "verify-agent",
        lambda c, a: onboard.verify_agent(c, ad_id, actor=_label(a)),
        pre,
    )


@router.post("/admin/pilot/creatives/{ad_id}/approve")
def admin_pilot_approve(ad_id: int, _body: Empty, request: Request) -> Response:
    return _creative_action(
        request, ad_id, "approve", lambda c, a: onboard.approve_creative(c, ad_id, actor=_label(a))
    )


@router.post("/admin/pilot/creatives/{ad_id}/reject")
def admin_pilot_reject(ad_id: int, body: RejectBody, request: Request) -> Response:
    return _creative_action(
        request,
        ad_id,
        "reject",
        lambda c, a: onboard.reject_creative(c, ad_id, actor=_label(a), reason=body.reason),
    )


@router.post("/admin/pilot/bookings")
def admin_pilot_book(body: BookBody, request: Request) -> Response:
    _, h, err = _gate(request)
    if err:
        return err
    page = body.page.strip().strip("/").lower()

    def work(ops: psycopg.Connection, actor: int) -> Response:
        try:
            placement = booking.book(
                ops, body.ad_id, page, body.lane, body.start, body.weeks, _label(actor)
            )
        except booking.BookingConflict as exc:
            raise _Refused(409, "conflict", str(exc)) from exc
        except booking.BookingError as exc:
            raise _Refused(400, "bad_request", str(exc)) from exc
        return _json({"ok": True, "placement_id": placement})

    detail = {
        "page": page[:200],
        "weeks": body.weeks,
        "lane": body.lane,
        "start": body.start.isoformat(),
    }
    return _execute(h, "POST /admin/pilot/bookings", f"ad:{body.ad_id}", detail, work)


@router.post("/admin/listings/contacts/{contact_id}/reveal")
def admin_reveal_listing_contact(contact_id: int, body: RevealBody, request: Request) -> Response:
    """One listing contact value, in the clear, for a stated reason. Same-origin, rate limited, step-up checked; the read is logged twice (vault and admin log)."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request) or not _reveal_allowed(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        if not body.reason.strip():
            return _json(
                {"error": "reason_required", "message": "A reason is required to read a contact."},
                400,
            )
        value = conn.execute(
            "SELECT members.admin_listing_contact_reveal(%s, %s, %s)", (h, contact_id, body.reason)
        ).fetchone()[0]
    return (
        _json({"value": value})
        if value is not None
        else _json({"error": "unknown_contact", "message": "Unknown contact."}, 404)
    )
