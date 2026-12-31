"""Advertiser portal service (Plan 3 Task 5): password + optional TOTP, CSRF, secure cookies.

Architecture: a separate FastAPI service with its own database login (a member of atlas_portal).
That role can only EXECUTE the portal.* functions of migration 0037. Credentials are proven inside
the database (portal.authenticate), which returns a random session token; every data function
takes that token and derives the advertiser from it, so this process holds no tenant argument
that could be forged and no credential store it could leak. Handlers here validate input, store
images, and render.
"""

import base64
import csv
import hmac
import io
import logging
import os
import secrets
import threading
import time
import urllib.parse
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, NamedTuple
from zoneinfo import ZoneInfo

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from psycopg_pool import ConnectionPool, PoolTimeout
from starlette.datastructures import FormData, UploadFile

from atlas_platform.admin.limits import BodyLimitMiddleware
from atlas_platform.ads import SLOTS, assets, qr
from atlas_platform.portal import builder, render

log = logging.getLogger("atlas.portal")
HERE = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))
IST = ZoneInfo("Asia/Kolkata")
SESSION_COOKIE = "atlas_advertiser_session"
PRE_COOKIE = "atlas_advertiser_pre"
SESSION_HOURS = 8
PRE_MINUTES = 30
PORTAL_CONNECTIONS_MAX = 4
POOL_TIMEOUT_S = 2.0
STATEMENT_TIMEOUT_MS = 30_000
MIN_PASSWORD_LEN = 12
MAX_FORM_BYTES = 64 * 1024
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # two images of up to 2 MB plus form overhead
UPLOAD_PATHS = ("/advertiser/creatives/save", "/advertiser/creatives/preview")
LEAD_STATUSES = ("new", "contacted", "site_visit", "won", "lost")
MAX_RANGE_DAYS = 366
DEFAULT_RANGE_DAYS = 28
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
)
ISSUER = "Realty Atlas Advertisers"
CSV_COLUMNS = ("lead_id", "received_at", "creative", "page", "status", "notes", "follow_up")
TEMPLATES.env.filters["ist"] = lambda v: (
    v.astimezone(IST).strftime("%d %b %Y %H:%M IST") if v else ""
)


@dataclass(frozen=True)
class PortalConfig:
    dsn: str  # the portal login role (member of atlas_portal)
    data_key: str  # atlas.portal_key: encrypts TOTP seeds inside the database
    asset_dir: str | None = None

    @classmethod
    def from_env(cls) -> "PortalConfig":
        missing = [
            v for v in ("ADVERTISER_DATABASE_URL", "ATLAS_PORTAL_KEY") if not os.environ.get(v)
        ]
        if missing:
            raise RuntimeError(f"{', '.join(missing)} is not set")
        return cls(
            dsn=os.environ["ADVERTISER_DATABASE_URL"],
            data_key=os.environ["ATLAS_PORTAL_KEY"],
            asset_dir=os.environ.get("ATLAS_AD_ASSET_DIR"),
        )


class Me(NamedTuple):
    token: str
    user_id: int
    advertiser_id: int
    advertiser: str
    kind: str
    email: str
    role: str
    csrf: str
    has_totp: bool


class NotSignedIn(Exception):
    pass


class RateLimiter:
    """At most `limit` events per `window` seconds per key, in process memory (one worker).
    ponytail: per-process counters; with more than one worker the effective limit is
    limit x workers. Fine for the pilot; move to the database if the portal is ever scaled out."""

    def __init__(self, limit: int, window: int, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._events: dict = {}
        self._lock = threading.Lock()

    def allow(self, key) -> bool:
        now = self.clock()
        with self._lock:
            q = self._events.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


def body_limit(path: str) -> int:
    return MAX_UPLOAD_BYTES if path in UPLOAD_PATHS else MAX_FORM_BYTES


def _today() -> date:
    return datetime.now(IST).date()


def create_portal_app(config: PortalConfig | None = None) -> FastAPI:
    cfg = config or PortalConfig.from_env()  # fail fast on missing config
    pool = ConnectionPool(
        cfg.dsn,
        min_size=0,
        max_size=PORTAL_CONNECTIONS_MAX,
        timeout=POOL_TIMEOUT_S,
        configure=lambda c: c.execute(
            "SELECT set_config('atlas.portal_key', %s, false)", (cfg.data_key,)
        ),
        kwargs={"autocommit": True, "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS}"},
        open=True,
    )
    previews_limit = RateLimiter(limit=120, window=60)
    writes_limit = RateLimiter(limit=60, window=60)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        pool.close()

    app = FastAPI(
        title="Realty Atlas advertisers", docs_url=None, redoc_url=None, lifespan=lifespan
    )
    app.add_middleware(BodyLimitMiddleware, limit_for=body_limit)

    @contextmanager
    def db() -> Iterator[psycopg.Connection]:
        with pool.connection() as conn:
            yield conn

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = CSP
        return response

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolTimeout)
    def db_unavailable(_request: Request, exc: Exception):
        log.error("database unavailable: %s", type(exc).__name__)  # never the message
        return JSONResponse({"error": "service_unavailable"}, status_code=503)

    @app.exception_handler(NotSignedIn)
    def not_signed_in(request: Request, _exc: NotSignedIn):
        if request.method == "GET":
            return RedirectResponse("/advertiser/login", status_code=303)
        return JSONResponse({"error": "not_signed_in"}, status_code=401)

    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        wants_html = "text/html" in request.headers.get("accept", "")
        if wants_html and not request.url.path.endswith("/preview"):
            return page(request, "error.html", status_code=exc.status_code, message=exc.detail)
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    def page(request: Request, name: str, status_code: int = 200, me: Me | None = None, **ctx):
        ctx |= {"me": me, "csrf_token": me.csrf if me else ctx.get("csrf_token")}
        return TEMPLATES.TemplateResponse(request, name, ctx, status_code=status_code)

    # -- sessions and CSRF ----------------------------------------------------------------------
    def current(request: Request) -> Me:
        token = request.cookies.get(SESSION_COOKIE)
        if token and len(token) <= 128:
            with db() as conn:
                row = conn.execute("SELECT * FROM portal.session_info(%s)", (token,)).fetchone()
            if row:
                return Me(token, *row)
        raise NotSignedIn

    Authed = Annotated[Me, Depends(current)]

    class Guard(NamedTuple):
        me: Me
        form: FormData

    async def guarded(request: Request, me: Authed) -> Guard:
        form = await request.form()
        supplied = request.headers.get("x-csrf-token") or form.get("csrf_token")
        if not supplied or not secrets.compare_digest(str(supplied), me.csrf):
            raise HTTPException(403, "bad csrf token")
        return Guard(me, form)

    Guarded = Annotated[Guard, Depends(guarded)]

    def pre_token(request: Request) -> str:
        cookie = request.cookies.get(PRE_COOKIE, "")
        return cookie if 20 <= len(cookie) <= 64 and cookie.isascii() and cookie.isalnum() else ""

    async def pre_form(request: Request) -> FormData:
        """A form POSTed before any session: double-submit CSRF (cookie must equal the field)."""
        form = await request.form()
        cookie, field = pre_token(request), str(form.get("csrf_token") or "")
        if not cookie or not hmac.compare_digest(cookie, field):
            raise HTTPException(403, "bad csrf token")
        return form

    PreForm = Annotated[FormData, Depends(pre_form)]

    def with_pre_cookie(request: Request, response: Response, token: str) -> None:
        response.set_cookie(
            PRE_COOKIE, token, max_age=PRE_MINUTES * 60, httponly=True, secure=True,
            samesite="strict", path="/advertiser",
        )  # fmt: skip

    def pre_page(request: Request, name: str, status_code: int = 200, **ctx):
        token = pre_token(request) or secrets.token_hex(24)
        response = page(request, name, status_code=status_code, csrf_token=token, **ctx)
        with_pre_cookie(request, response, token)
        return response

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def limited(limiter: RateLimiter, me: Me) -> None:
        if not limiter.allow(me.user_id):
            raise HTTPException(429, "too many requests; wait a minute")

    # -- sign in / out ---------------------------------------------------------------------------
    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/advertiser/static/builder.js")
    def builder_js():
        return FileResponse(HERE / "static" / "builder.js", media_type="text/javascript")

    @app.get("/advertiser/login", response_class=HTMLResponse)
    def login_form(request: Request):
        return pre_page(request, "login.html")

    @app.post("/advertiser/login")
    def login(request: Request, form: PreForm):
        with db() as conn:
            row = conn.execute(
                "SELECT status, token, csrf FROM portal.authenticate(%s, %s, %s, %s)",
                (
                    str(form.get("email") or ""),
                    str(form.get("password") or ""),
                    str(form.get("totp") or "").strip(),
                    client_ip(request),
                ),
            ).fetchone()
        status, token, _csrf = row
        if status == "locked":  # the branded form again, with the way back: never a bare JSON page
            locked = pre_page(
                request, "login.html", status_code=429,
                error="Too many sign-in attempts. Try again in 15 minutes.",
            )  # fmt: skip
            locked.headers["Retry-After"] = "900"
            return locked
        if status != "ok":
            return pre_page(
                request, "login.html", status_code=401, error="Those details did not work."
            )
        response = RedirectResponse("/advertiser/", status_code=303)
        response.set_cookie(
            SESSION_COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True, secure=True,
            samesite="strict", path="/advertiser",
        )  # fmt: skip
        response.delete_cookie(PRE_COOKIE, path="/advertiser")
        return response

    @app.post("/advertiser/logout")
    def logout(g: Guarded):
        with db() as conn:
            conn.execute("SELECT portal.session_delete(%s)", (g.me.token,))
        response = RedirectResponse("/advertiser/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/advertiser")
        return response

    @app.get("/advertiser/setup", response_class=HTMLResponse)
    def setup_form(request: Request, token: str = ""):
        with db() as conn:
            email = conn.execute("SELECT portal.invite_peek(%s)", (token[:128],)).fetchone()[0]
        if email is None:
            raise HTTPException(404, "this invitation is not valid or has expired")
        return pre_page(request, "setup.html", invite=token, email=email)

    @app.post("/advertiser/setup")
    def setup(request: Request, form: PreForm):
        token, password = str(form.get("token") or "")[:128], str(form.get("password") or "")
        if len(password) < MIN_PASSWORD_LEN or len(password.encode()) > 72:
            raise HTTPException(400, f"the password must be {MIN_PASSWORD_LEN} to 72 characters")
        enable = form.get("enable_totp") == "yes"
        with db() as conn:
            email = conn.execute("SELECT portal.invite_peek(%s)", (token,)).fetchone()[0]
            secret_hex = conn.execute(
                "SELECT portal.invite_accept(%s, %s, %s, %s)",
                (token, password, enable, client_ip(request)),
            ).fetchone()[0]
        if secret_hex is None:
            raise HTTPException(404, "this invitation is not valid or has expired")
        uri = key = None
        if secret_hex:
            key = base64.b32encode(bytes.fromhex(secret_hex)).decode()
            label = urllib.parse.quote(f"{ISSUER}:{email or 'account'}")
            uri = f"otpauth://totp/{label}?secret={key}&issuer={urllib.parse.quote(ISSUER)}"
        response = page(request, "setup_done.html", totp_key=key, totp_uri=uri)
        response.delete_cookie(PRE_COOKIE, path="/advertiser")
        return response

    # -- screens: placements, funnel -------------------------------------------------------------
    @app.get("/advertiser/", response_class=HTMLResponse)
    def dashboard(request: Request, me: Authed):
        with db() as conn:
            rows = conn.execute("SELECT * FROM portal.my_placements(%s)", (me.token,)).fetchall()
        keys = ("placement_id", "page_path", "slot", "lane", "during", "state", "ad_id",
                "headline", "ad_status", "creative_format")  # fmt: skip
        placements = []
        for r in rows:
            d = dict(zip(keys, r, strict=True))
            d["last_day"] = d["during"].upper - timedelta(days=1)  # the range is half-open
            placements.append(d)
        return page(request, "dashboard.html", me=me, placements=placements, labels=render.LABEL)

    def parse_range(start: str | None, end: str | None) -> tuple[date, date]:
        try:
            to = date.fromisoformat(end) if end else _today()
            frm = (
                date.fromisoformat(start) if start else to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
            )
        except ValueError as exc:
            raise HTTPException(400, "dates must look like 2027-01-31") from exc
        if frm > to:
            raise HTTPException(400, "the start date must not be after the end date")
        if (to - frm).days >= MAX_RANGE_DAYS:
            raise HTTPException(400, f"choose at most {MAX_RANGE_DAYS} days")
        return frm, to

    @app.get("/advertiser/funnel", response_class=HTMLResponse)
    def funnel(request: Request, me: Authed):
        qs = request.query_params  # `from` is a Python keyword, so it is read here
        frm, to = parse_range(qs.get("from"), qs.get("to"))
        with db() as conn:
            rows = conn.execute(
                "SELECT * FROM portal.my_funnel(%s, %s, %s)", (me.token, frm, to)
            ).fetchall()
        keys = ("placement_id", "page_path", "slot", "ad_id", "headline", "eligible", "served",
                "measurable", "viewable", "opens", "form_starts", "verified_leads",
                "page_first_day", "forecast_per_day")  # fmt: skip
        out = []
        for r in rows:
            d = dict(zip(keys, r, strict=True))
            d["ctr"] = f"{d['opens'] / d['viewable']:.1%}" if d["viewable"] else None
            out.append(d)
        return page(request, "funnel.html", me=me, rows=out, frm=frm, to=to)

    # -- creatives -------------------------------------------------------------------------------
    def load_ad(conn, me: Me, ad_id: int) -> dict:
        ad = conn.execute("SELECT portal.ad_get(%s, %s)", (me.token, ad_id)).fetchone()[0]
        if ad is None:
            raise HTTPException(404, "creative not found")
        return ad

    def run_builder(conn, me: Me, fields, existing, image=None, qr_image=None) -> dict:
        return builder.build(
            conn, me.token, kind=me.kind, advertiser=me.advertiser, fields=fields,
            existing=existing, image=image, qr_image=qr_image, asset_dir=cfg.asset_dir,
        )  # fmt: skip

    @app.get("/advertiser/creatives", response_class=HTMLResponse)
    def creatives(request: Request, me: Authed):
        with db() as conn:
            rows = conn.execute("SELECT * FROM portal.ad_list(%s)", (me.token,)).fetchall()
        keys = ("ad_id", "slot", "kind", "headline", "status", "reject_reason", "updated_at",
                "creative_format")  # fmt: skip
        return page(
            request, "creatives.html", me=me, ads=[dict(zip(keys, r, strict=True)) for r in rows]
        )

    def builder_page(request: Request, me: Authed, ad: dict | None):
        existing = ad or {}
        fields = {k: existing.get(k) for k in builder.FIELDS} | {
            "slot": existing.get("slot") or "strip"
        }
        with db() as conn:
            result = run_builder(conn, me, fields, existing)
        editable = ad is None or ad["status"] in ("draft", "rejected")
        return page(request, "creative.html", me=me, ad=ad, fields=fields, editable=editable,
                    slots=SLOTS, labels=render.LABEL, **result)  # fmt: skip

    @app.get("/advertiser/creatives/new", response_class=HTMLResponse)
    def creative_new(request: Request, me: Authed):
        return builder_page(request, me, None)

    @app.get("/advertiser/creatives/{ad_id}", response_class=HTMLResponse)
    def creative_view(request: Request, me: Authed, ad_id: int):
        with db() as conn:
            ad = load_ad(conn, me, ad_id)
        return builder_page(request, me, ad)

    async def read_upload(form: FormData, name: str) -> bytes | None:
        item = form.get(name)
        if isinstance(item, UploadFile):
            data = await item.read()
            return data or None
        return None

    @app.post("/advertiser/creatives/preview")
    async def creative_preview(g: Guarded):
        limited(previews_limit, g.me)
        image, qr_image = await read_upload(g.form, "image"), await read_upload(g.form, "qr")
        return await _preview(g, image, qr_image)

    def _preview_sync(g: Guard, image, qr_image):
        fields = {k: str(g.form.get(k) or "") for k in builder.FIELDS}
        with db() as conn:
            existing = None
            ad_id = str(g.form.get("ad_id") or "")
            if ad_id.isdigit():
                existing = load_ad(conn, g.me, int(ad_id))
            result = run_builder(conn, g.me, fields, existing, image, qr_image)
        return {
            "checklist": result["checklist"],
            "previews": result["previews"],
            "ready": result["ready"],
        }

    async def _preview(g: Guard, image, qr_image):
        from starlette.concurrency import run_in_threadpool

        return JSONResponse(await run_in_threadpool(_preview_sync, g, image, qr_image))

    @app.post("/advertiser/creatives/save")
    async def creative_save(g: Guarded):
        limited(writes_limit, g.me)
        image, qr_image = await read_upload(g.form, "image"), await read_upload(g.form, "qr")
        from starlette.concurrency import run_in_threadpool

        return await run_in_threadpool(_save, g, image, qr_image)

    def _save(g: Guard, image, qr_image):
        me, form = g.me, g.form
        fields = {k: str(form.get(k) or "").strip() for k in builder.FIELDS}
        if fields["slot"] not in SLOTS:
            raise HTTPException(400, "choose one of the five slots")
        raw_id = str(form.get("ad_id") or "")
        with db() as conn:
            existing = None
            if raw_id:
                existing = load_ad(conn, me, int(raw_id)) if raw_id.isdigit() else None
                if existing is None or existing["status"] not in ("draft", "rejected"):
                    raise HTTPException(404, "creative not found or not editable")
            result = run_builder(conn, me, fields, existing, image, qr_image)
            blocking = [c for c in result["checklist"] if c["required"] and c["ok"] is False
                        and c["id"] not in ("policy", "qr")]  # fmt: skip
            blocking += [c for c in result["checklist"] if c["id"] == "image" and c["ok"] is False]
            if blocking:
                raise HTTPException(
                    400, "; ".join(f"{c['label']}: {c['detail']}" for c in blocking)
                )
            image_url = (existing or {}).get("image_url")
            if form.get("remove_image") == "yes":
                image_url = None
            qr_asset = (existing or {}).get("rera_qr_asset")
            try:
                if image:
                    image_url = assets.store_ad_image(image, cfg.asset_dir)
                if qr_image:
                    qr_asset = assets.store_ad_image(qr_image, cfg.asset_dir, lossless=True)
            except (assets.AdImageError, assets.AssetConfigError) as exc:
                raise HTTPException(400, str(exc)) from exc
            try:
                new_id = conn.execute(
                    "SELECT portal.ad_save(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (me.token, int(raw_id) if raw_id else None, fields["slot"], fields["headline"],
                     fields["body"], fields["cta_url"], image_url, fields["rera_project_no"],
                     fields["rera_agent_no"], qr_asset),
                ).fetchone()[0]  # fmt: skip
            except (psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation) as exc:
                raise HTTPException(400, "one of the fields is not valid; check the list") from exc
        if new_id is None:
            raise HTTPException(404, "creative not found or not editable")
        return RedirectResponse(f"/advertiser/creatives/{new_id}", status_code=303)

    @app.post("/advertiser/creatives/{ad_id}/submit")
    def creative_submit(ad_id: int, g: Guarded):
        limited(writes_limit, g.me)
        me = g.me
        with db() as conn:
            ad = load_ad(conn, me, ad_id)
            if ad["status"] not in ("draft", "rejected"):
                raise HTTPException(404, "creative not found or not submittable")
            if me.kind == "project":
                data = builder._stored_bytes(cfg.asset_dir, ad.get("rera_qr_asset"))
                if data is None:
                    raise HTTPException(400, "creative policy: upload the GujRERA QR image first")
                try:
                    qr.verify_bytes(data, ad.get("rera_project_no") or "")
                except qr.QrRejected as exc:
                    raise HTTPException(400, f"creative policy: {exc}") from exc
            try:
                done = conn.execute(
                    "SELECT portal.ad_submit(%s, %s)", (me.token, ad_id)
                ).fetchone()[0]
            except psycopg.errors.RaiseException as exc:
                raise HTTPException(
                    400, exc.diag.message_primary or "creative policy failed"
                ) from exc
        if done is None:
            raise HTTPException(404, "creative not found or not submittable")
        return RedirectResponse(f"/advertiser/creatives/{ad_id}", status_code=303)

    # -- lead CRM shell -------------------------------------------------------------------------
    def lead_rows(conn, me: Me) -> list[dict]:
        keys = ("lead_id", "received_at", "ad_id", "headline", "page_path", "status", "notes",
                "follow_up", "updated_at")  # fmt: skip
        rows = conn.execute("SELECT * FROM portal.lead_list(%s)", (me.token,)).fetchall()
        return [dict(zip(keys, r, strict=True)) for r in rows]

    @app.get("/advertiser/leads", response_class=HTMLResponse)
    def leads(request: Request, me: Authed):
        with db() as conn:
            rows = lead_rows(conn, me)
        return page(request, "leads.html", me=me, leads=rows, statuses=LEAD_STATUSES)

    @app.get("/advertiser/leads.csv")
    def leads_csv(me: Authed):
        with db() as conn:
            rows = lead_rows(conn, me)
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for r in rows:
            writer.writerow([_cell(v) for v in (
                r["lead_id"], r["received_at"].astimezone(IST).isoformat(timespec="minutes"),
                r["headline"], r["page_path"], r["status"], r["notes"], r["follow_up"])])  # fmt: skip
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="leads.csv"'},
        )

    @app.post("/advertiser/leads/{lead_id}")
    def lead_update(lead_id: int, g: Guarded):
        limited(writes_limit, g.me)
        form = g.form
        status, notes = str(form.get("status") or ""), str(form.get("notes") or "").strip()
        if status not in LEAD_STATUSES:
            raise HTTPException(400, "status must be one of: " + ", ".join(LEAD_STATUSES))
        if len(notes) > 2000:
            raise HTTPException(400, "notes must be 2000 characters or fewer")
        raw = str(form.get("follow_up") or "").strip()
        try:
            follow = date.fromisoformat(raw) if raw else None
        except ValueError as exc:
            raise HTTPException(400, "the follow-up date must look like 2027-01-31") from exc
        with db() as conn:
            ok = conn.execute(
                "SELECT portal.lead_update(%s, %s, %s, %s, %s)",
                (g.me.token, lead_id, status, notes, follow),
            ).fetchone()[0]
        if not ok:
            raise HTTPException(404, "lead not found")
        return RedirectResponse("/advertiser/leads", status_code=303)

    return app


def _cell(value) -> str:
    """A CSV cell that a spreadsheet will not run as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def app_factory() -> FastAPI:
    """uvicorn entry point: `uvicorn atlas_platform.portal.app:app_factory --factory`."""
    return create_portal_app()
