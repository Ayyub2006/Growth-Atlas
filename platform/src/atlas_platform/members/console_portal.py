"""Console single sign-in, slice C: the rest of the advertiser portal under /api/v1/auth/advertiser/*.

Funnel, placements, leads.csv, and the creative builder (read, live preview, save, submit for review, image and QR upload), all for a signed-in
`advertiser` member. The advertiser is read from the SESSION in the database (members.my_advertiser, via `_advertiser`); no route or SQL function
takes an advertiser id, so another advertiser's creative, lead, placement or uploaded image cannot be named. A creative id that is not yours
answers 404, the same as one that does not exist.

Account setup is NOT ported on purpose: advertiser accounts are invite-only member accounts (members.cli_bind_advertiser, run on the server by the
database owner). The old portal's emailed invite token / password / TOTP setup is replaced by the member sign-in; there is no self-service route
that makes anyone an advertiser, and no second credential store.

Uploads: PNG / JPEG / WebP by magic bytes (never the extension or the Content-Type), 2 MB per image and 5 MB per request, decoded and re-encoded
to WebP so metadata is dropped, stored under a SHA-256 name by ads/assets.py (no path or file name from the request) in ATLAS_AD_ASSET_DIR. The
API service needs that volume (same one the old portal wrote); without it an upload answers 503 and nothing else is affected.
"""

import csv
import io
import logging
import os
import time
from collections import deque
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from atlas_platform.accounts import links
from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.ads import SLOTS, assets, qr
from atlas_platform.members.api import COOKIE, _advertiser
from atlas_platform.members.console_api import _limited, _write_allowed
from atlas_platform.portal import checklist, render
from atlas_platform.portal.builder import FIELDS, _data_uri, _stored_bytes

log = logging.getLogger("atlas.console_portal")
router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)

IST = ZoneInfo("Asia/Kolkata")
MAX_BODY = 5 * 1024 * 1024  # two images of up to 2 MB plus form overhead (same as the old portal)
MAX_RANGE_DAYS, DEFAULT_RANGE_DAYS = 366, 28
CSV_COLUMNS = ("lead_id", "received_at", "creative", "page", "status", "notes", "follow_up")
EDITABLE = ("draft", "rejected")


class Window:
    """At most `limit` events per `window` seconds per session cookie (no address stored). ponytail: per-process memory, so N workers allow
    N x limit; fine for one API worker and a human-scale console (same ceiling and upgrade path as console_api._write_allowed)."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window, self._q = limit, window, {}

    def allow(self, request: Request, now: float | None = None, by_ip: bool = False) -> bool:
        ip = request.client.host if request.client else "-"
        key = ip if by_ip else (request.cookies.get(COOKIE) or ip)
        t = time.monotonic() if now is None else now
        q = self._q.setdefault(key, deque())
        while q and t - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(t)
        if len(self._q) > 5000:
            for k in [k for k, v in self._q.items() if not v or t - v[-1] > self.window]:
                del self._q[k]
        return True


_ip_gate = Window(
    240
)  # per client address, so a fresh random cookie per request buys no new bucket (checked before the body is read)
_previews = Window(120)  # live preview, debounced in the page: about 3 a second at most
_csv = Window(10)
_ERR_BODY = {
    "error": "too_large",
    "message": "That upload is too large (5 MB in all, 2 MB per image).",
}


def _strict_origin(request: Request) -> bool:
    """A multipart POST must NAME this site as its origin (a missing Origin is refused, unlike the JSON routes: a form can be sent cross-site)."""
    return request.headers.get("origin") == links.base_url()


async def _read_form(request: Request):
    """The multipart form, with the body capped BEFORE it is parsed (the API has no body-limit middleware of its own)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY:
        return None
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            return None
        chunks.append(chunk)
    request._body = b"".join(
        chunks
    )  # Starlette's stream() replays a cached body, so form() parses these same bytes
    return await request.form(max_files=2, max_fields=20)


async def _upload(form, name: str) -> bytes | None:
    item = form.get(name)
    if isinstance(item, UploadFile):
        data = await item.read(assets.MAX_BYTES + 1)
        return data or None
    return None


def _fields(form, *, strip: bool) -> dict:
    out = {k: str(form.get(k) or "") for k in FIELDS}
    return {k: v.strip() for k, v in out.items()} if strip else out


def _own_creative(conn, h, raw_id) -> dict | None:
    """The creative with this id IF it belongs to the session's advertiser (the database answers NULL for anyone else's)."""
    raw = str(raw_id or "")
    if not raw.isdigit() or int(raw) > 2**62:
        return None
    return conn.execute("SELECT members.advertiser_creative_get(%s, %s)", (h, int(raw))).fetchone()[
        0
    ]


def _build(
    conn, h, *, kind: str, advertiser: str, fields: dict, existing: dict | None, image, qr_image
) -> dict:
    """portal/builder.build, with the session hash in place of the portal token: the checklist, the slot previews and `ready` for the creative
    as it would be saved now. Same checklist.evaluate and render.previews, so the rules and the markup are the old portal's."""
    asset_dir = os.environ.get("ATLAS_AD_ASSET_DIR")
    existing = existing or {}
    ad = {k: (fields.get(k) or "").strip() or None for k in FIELDS}
    ad |= {"advertiser": advertiser, "ad_kind": kind}
    if kind == "project":
        ad["rera_agent_no"] = None
    else:
        ad["rera_project_no"] = None
    image_state, image_src = ("none", ""), existing.get("image_url")
    if image:
        try:
            image_src = _data_uri(assets.validated_webp(image), thumb=True)
            image_state = ("ok", "Image attached; it is checked and re-encoded when you save")
        except assets.AdImageError as exc:
            image_state, image_src = ("bad", str(exc)), existing.get("image_url")
    elif image_src:
        image_state = ("ok", "Image attached")
    qr_state, qr_src = None, existing.get("rera_qr_asset")
    if kind == "project":
        number, data = ad["rera_project_no"] or "", None
        if qr_image:
            try:
                data = assets.validated_webp(qr_image, lossless=True)
                qr_src = _data_uri(data, thumb=False)
            except assets.AdImageError as exc:
                qr_state, qr_src = ("bad", str(exc)), existing.get("rera_qr_asset")
        else:
            data = _stored_bytes(asset_dir, qr_src)
        if qr_state is None:
            if data is None:
                qr_state = ("missing", "")
            elif not number:
                qr_state = ("bad", "Enter the RERA project number to check the QR against it")
            else:
                try:
                    qr_state = ("ok", f"QR read: {qr.verify_bytes(data, number).decoded[:80]}")
                except qr.QrRejected as exc:
                    qr_state = ("bad", str(exc))
    ad["image_url"], ad["rera_qr_asset"] = image_src, qr_src
    ad["creative_format"] = "image_text" if image_src else "text"
    violations = conn.execute(
        "SELECT members.advertiser_policy_check(%s, %s, %s)", (h, ad["headline"], ad["body"])
    ).fetchone()[0]
    known = None
    if kind == "project" and ad["rera_project_no"]:
        known = conn.execute(
            "SELECT members.advertiser_rera_known(%s, %s)", (h, ad["rera_project_no"])
        ).fetchone()[0]
    items = checklist.evaluate(
        {k: ad.get(k) for k in FIELDS},
        kind,
        violations=violations,
        rera_known=known,
        qr=qr_state,
        image=image_state,
    )
    return {"checklist": items, "previews": render.previews(ad), "ready": checklist.ready(items)}


def _profile(conn, h) -> dict:
    return conn.execute("SELECT members.advertiser_profile(%s)", (h,)).fetchone()[0]


# ── dashboard and funnel
@router.get("/advertiser/profile")
def advertiser_profile(request: Request) -> Response:
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        return _json({**_profile(conn, h), "slots": list(SLOTS), "slot_labels": render.LABEL})


@router.get("/advertiser/placements")
def advertiser_placements(request: Request) -> Response:
    """Where the signed-in advertiser's creatives are placed and whether each is live, scheduled, paused, ended or killed."""
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = conn.execute("SELECT members.advertiser_placements(%s)", (h,)).fetchone()[0]
    return _json({"placements": rows})


def _range(start: str | None, end: str | None) -> tuple[date, date] | str:
    try:
        to = date.fromisoformat(end) if end else datetime.now(IST).date()
        frm = date.fromisoformat(start) if start else to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    except ValueError:
        return "Dates must look like 2027-01-31."
    if frm > to:
        return "The start date must not be after the end date."
    if (to - frm).days >= MAX_RANGE_DAYS:
        return f"Choose at most {MAX_RANGE_DAYS} days."
    return frm, to


@router.get("/advertiser/funnel")
def advertiser_funnel(request: Request) -> Response:
    """Per placement: eligible, served, viewable, opens, form starts, verified leads, click rate, page forecast. Own placements only."""
    got = _range(request.query_params.get("from"), request.query_params.get("to"))
    if isinstance(got, str):
        return _json({"error": "bad_range", "message": got}, 400)
    frm, to = got
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = conn.execute(
            "SELECT members.advertiser_funnel(%s, %s, %s)", (h, frm, to)
        ).fetchone()[0]
    for r in rows:
        r["ctr"] = f"{r['opens'] / r['viewable']:.1%}" if r["viewable"] else None
    return _json({"from": frm.isoformat(), "to": to.isoformat(), "rows": rows})


# ── leads.csv
def _cell(value) -> str:
    """A CSV cell a spreadsheet will not run as a formula (same rule as the old portal)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/advertiser/leads.csv")
def advertiser_leads_csv(request: Request) -> Response:
    """The signed-in advertiser's OWN leads as a download. Same-origin GET only; 10 a minute."""
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return _json({"error": "bad_origin"}, 403)
    if not _csv.allow(request):
        return _limited()
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        rows = conn.execute("SELECT members.advertiser_leads_export(%s)", (h,)).fetchone()[0]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        got = datetime.fromisoformat(r["received_at"]).astimezone(IST).isoformat(timespec="minutes")
        # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection -- every cell passes through _cell (formula guard, tested)
        w.writerow(
            [
                _cell(v)
                for v in (
                    r["lead_id"],
                    got,
                    r["headline"],
                    r["page_path"],
                    r["status"],
                    r["notes"],
                    r["follow_up"],
                )
            ]
        )
    return Response(
        buf.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leads.csv"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )  # fmt: skip


# ── creative builder
@router.get("/advertiser/creatives/{ad_id:int}")
def advertiser_creative(ad_id: int, request: Request) -> Response:
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        ad = _own_creative(conn, h, ad_id)
    if ad is None:
        return _json({"error": "not_found", "message": "Creative not found."}, 404)
    return _json({"creative": ad, "editable": ad["status"] in EDITABLE})


def _session_denied(request: Request) -> Response | None:
    with account_conn(request) as conn:
        return _advertiser(conn, request)[2]


async def _builder_form(request: Request, limiter: Window | None):
    """Common gate for the multipart routes: strict origin, rate limit, capped body. Returns (form, error response)."""
    if not _strict_origin(request):
        return None, _json({"error": "bad_origin"}, 403)
    if not _ip_gate.allow(request, by_ip=True):
        return None, _limited()
    denied = await run_in_threadpool(
        _session_denied, request
    )  # sign-in BEFORE any body is read or parsed
    if denied is not None:
        return None, denied
    if limiter is not None and not limiter.allow(request):
        return None, _limited()
    if limiter is None and not _write_allowed(request):
        return None, _limited()
    form = await _read_form(request)
    return (form, None) if form is not None else (None, _json(_ERR_BODY, 413))


@router.post("/advertiser/creatives/preview")
async def advertiser_creative_preview(request: Request) -> Response:
    """The live checklist and every slot preview for the form as typed (and any image just attached). Nothing is stored."""
    form, bad = await _builder_form(request, _previews)
    if bad:
        return bad
    image, qr_image = await _upload(form, "image"), await _upload(form, "qr")
    return await run_in_threadpool(_preview, request, form, image, qr_image)


def _preview(request: Request, form, image, qr_image) -> Response:
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            return err
        existing = _own_creative(conn, h, form.get("ad_id")) if form.get("ad_id") else None
        if form.get("ad_id") and existing is None:
            return _json({"error": "not_found", "message": "Creative not found."}, 404)
        prof = _profile(conn, h)
        out = _build(
            conn,
            h,
            kind=prof["kind"],
            advertiser=prof["advertiser"],
            fields=_fields(form, strip=False),
            existing=existing,
            image=image,
            qr_image=qr_image,
        )
    return _json(out)


class _Rejected(Exception):
    def __init__(self, status: int, error: str, message: str):
        self.status, self.error, self.message = status, error, message


@router.post("/advertiser/creatives/save")
async def advertiser_creative_save(request: Request) -> Response:
    """Create (no ad_id) or edit (a draft or rejected creative of this advertiser). Blocking checks and the image rules are the old portal's."""
    form, bad = await _builder_form(request, None)
    if bad:
        return bad
    image, qr_image = await _upload(form, "image"), await _upload(form, "qr")
    try:
        new_id = await run_in_threadpool(_save, request, form, image, qr_image)
    except _Rejected as exc:
        return _json({"error": exc.error, "message": exc.message}, exc.status)
    except assets.AssetConfigError:
        log.error("ad image upload unavailable: ATLAS_AD_ASSET_DIR is not set or not writable")
        return _json(
            {"error": "uploads_unavailable", "message": "Image upload is not available right now."},
            503,
        )
    except (psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation):
        return _json(
            {"error": "bad_field", "message": "One of the fields is not valid; check the list."},
            400,
        )
    return _json({"ok": True, "ad_id": new_id})


def _save(request: Request, form, image, qr_image) -> int:
    fields = _fields(form, strip=True)
    raw_id = str(form.get("ad_id") or "")
    with account_conn(request) as conn:
        _, h, err = _advertiser(conn, request)
        if err:
            raise _Rejected(err.status_code, "forbidden", "Not allowed.")
        if fields["slot"] not in SLOTS:
            raise _Rejected(400, "bad_slot", "Choose one of the five slots.")
        existing = None
        if raw_id:
            existing = _own_creative(conn, h, raw_id)
            if existing is None or existing["status"] not in EDITABLE:
                raise _Rejected(404, "not_found", "Creative not found or not editable.")
        prof = _profile(conn, h)
        result = _build(
            conn,
            h,
            kind=prof["kind"],
            advertiser=prof["advertiser"],
            fields=fields,
            existing=existing,
            image=image,
            qr_image=qr_image,
        )
        blocking = [
            c
            for c in result["checklist"]
            if c["required"] and c["ok"] is False and c["id"] not in ("policy", "qr")
        ]
        blocking += [c for c in result["checklist"] if c["id"] == "image" and c["ok"] is False]
        if blocking:
            raise _Rejected(
                400, "checklist", "; ".join(f"{c['label']}: {c['detail']}" for c in blocking)
            )
        image_url = (existing or {}).get("image_url")
        if form.get("remove_image") == "yes":
            image_url = None
        qr_asset = (existing or {}).get("rera_qr_asset")
        try:
            if image:
                image_url = assets.store_ad_image(image, None)
            if qr_image:
                qr_asset = assets.store_ad_image(qr_image, None, lossless=True)
        except assets.AdImageError as exc:
            raise _Rejected(400, "bad_image", str(exc)) from exc
        with (
            conn.transaction()
        ):  # a savepoint: a CHECK failure leaves the surrounding transaction usable
            new_id = conn.execute(
                "SELECT members.advertiser_creative_save(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (h, int(raw_id) if raw_id else None, fields["slot"], fields["headline"], fields["body"], fields["cta_url"], image_url,
                 fields["rera_project_no"], fields["rera_agent_no"], qr_asset),
            ).fetchone()[0]  # fmt: skip
    if new_id is None:
        raise _Rejected(404, "not_found", "Creative not found or not editable.")
    return new_id


@router.post("/advertiser/creatives/{ad_id:int}/submit")
def advertiser_creative_submit(ad_id: int, request: Request) -> Response:
    """draft or rejected -> submitted. Project ads re-check the stored GujRERA QR against the number first; the database re-runs the policy check."""
    if not _strict_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    try:
        with account_conn(request) as conn:
            _, h, err = _advertiser(conn, request)
            if err:
                return err
            ad = _own_creative(conn, h, ad_id)
            if ad is None or ad["status"] not in EDITABLE:
                return _json(
                    {"error": "not_found", "message": "Creative not found or not submittable."}, 404
                )
            if _profile(conn, h)["kind"] == "project":
                data = _stored_bytes(os.environ.get("ATLAS_AD_ASSET_DIR"), ad.get("rera_qr_asset"))
                if data is None:
                    return _json(
                        {
                            "error": "policy",
                            "message": "Creative policy: upload the GujRERA QR image first.",
                        },
                        400,
                    )
                try:
                    qr.verify_bytes(data, ad.get("rera_project_no") or "")
                except qr.QrRejected as exc:
                    return _json({"error": "policy", "message": f"Creative policy: {exc}"}, 400)
            with (
                conn.transaction()
            ):  # a savepoint: the policy RAISE leaves the surrounding transaction usable
                done = conn.execute(
                    "SELECT members.advertiser_creative_submit(%s, %s)", (h, ad_id)
                ).fetchone()[0]
    except psycopg.errors.RaiseException as exc:
        return _json(
            {"error": "policy", "message": exc.diag.message_primary or "Creative policy failed."},
            400,
        )
    if done is None:
        return _json(
            {"error": "not_found", "message": "Creative not found or not submittable."}, 404
        )
    return _json({"ok": True, "status": done})
