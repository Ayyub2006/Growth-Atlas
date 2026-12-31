"""Admin service: password + TOTP login, per-admin DB roles, CSRF (Plan 2 Task 4).

Pre-login lookups (users, sessions, the failure counter) run as the auth service role. Everything
an admin does afterwards runs on a connection opened AS THAT ADMIN'S OWN DB ROLE, so the vault's
access log names the real person (session_user). Total admin-side connections are capped at 4
(DATA_CONTRACT.md); a request that cannot get one in 2 s is a 503.
"""

import hashlib
import logging
import os
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool, PoolTimeout

from atlas_platform import importer
from atlas_platform.admin import auth, pilot, routes
from atlas_platform.admin.auth import Admin
from atlas_platform.admin.home_stats import home_stats
from atlas_platform.admin.limits import BodyLimitMiddleware
from atlas_platform.analytics import admin_api as analytics_admin

log = logging.getLogger("atlas.admin")
TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
TEMPLATES.env.filters["ist"] = routes.ist_time
COOKIE = "atlas_admin_session"
SESSION_HOURS = 8
MAX_FAILURES, FAILURE_WINDOW = 5, "15 minutes"
ADMIN_CONNECTIONS_MAX = 4  # DATA_CONTRACT.md connection budget
POOL_TIMEOUT_S = 2.0
MAX_FORM_BYTES = 64 * 1024  # every POST except an upload (login included) is tiny
STATEMENT_TIMEOUT_MS = 60_000
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'"


@dataclass(frozen=True)
class AdminConfig:
    auth_dsn: str  # login role in atlas_admin_auth
    base_dsn: str  # host/db only; user and password are added per admin
    totp_key: str
    pii_key: str
    env_file: Path | None = None
    clock: Callable[[], float] = field(default=time.time)

    @classmethod
    def from_env(cls) -> "AdminConfig":
        values = {}
        for attr, var in (
            ("auth_dsn", "ADMIN_AUTH_DATABASE_URL"),
            ("base_dsn", "ADMIN_DB_BASE_URL"),
            ("totp_key", "ADMIN_TOTP_KEY"),
            ("pii_key", "ATLAS_PII_KEY"),
        ):
            if not os.environ.get(var):
                raise RuntimeError(f"{var} is not set")
            values[attr] = os.environ[var]
        env_file = os.environ.get("ATLAS_ENV_FILE")
        return cls(env_file=Path(env_file) if env_file else None, **values)


class Pools:
    """Bounded connections: one small pool per DB login, all sharing a cap of 4 slots."""

    def __init__(self, config: AdminConfig):
        self._config = config
        self._pools: dict[str, ConnectionPool] = {}
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(ADMIN_CONNECTIONS_MAX)

    def _configure(self, conn: psycopg.Connection) -> None:
        # The vault key is a session setting set by this trusted service; never stored in the DB.
        conn.execute("SELECT set_config('atlas.pii_key', %s, false)", (self._config.pii_key,))

    def _pool(self, key: str, conninfo: str) -> ConnectionPool:
        with self._lock:
            if key not in self._pools:
                self._pools[key] = ConnectionPool(
                    conninfo,
                    min_size=0,
                    max_size=ADMIN_CONNECTIONS_MAX,
                    timeout=POOL_TIMEOUT_S,
                    configure=self._configure,
                    kwargs={
                        "autocommit": True,
                        "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
                    },
                    open=True,
                )
            return self._pools[key]

    @contextmanager
    def _checkout(self, key: str, conninfo: str) -> Iterator[psycopg.Connection]:
        if not self._slots.acquire(timeout=POOL_TIMEOUT_S):
            raise PoolTimeout("no admin connection slot free")
        try:
            with self._pool(key, conninfo).connection() as conn:
                yield conn
        finally:
            self._slots.release()

    def auth(self):
        return self._checkout("__auth__", self._config.auth_dsn)

    def as_admin(self, db_role: str):
        """A connection whose session_user is this admin's own DB role."""
        name = db_role.removeprefix("admin_")
        password = auth.db_password(name, self._config.env_file)
        if password is None:
            log.error("no DB password configured for admin role %s", db_role)  # name only
            raise PoolTimeout("admin database credentials are not configured")
        conninfo = make_conninfo(self._config.base_dsn, user=db_role, password=password)
        return self._checkout(db_role, conninfo)

    def close(self) -> None:
        for pool in self._pools.values():
            pool.close()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _failures(conn, ip: str, username: str) -> tuple[int, int]:
    row = conn.execute(
        "SELECT (SELECT count(*) FROM admin_login_failure WHERE ip=%(ip)s "
        f" AND at > now() - interval '{FAILURE_WINDOW}'), "
        "(SELECT count(*) FROM admin_login_failure WHERE username=%(u)s "
        f" AND at > now() - interval '{FAILURE_WINDOW}')",
        {"ip": ip, "u": username},
    ).fetchone()
    return row[0], row[1]


def _record_failure(conn, ip: str, username: str) -> None:
    conn.execute(
        "INSERT INTO admin_login_failure(ip, username) VALUES (%s,%s)", (ip, username[:64])
    )
    conn.execute("DELETE FROM admin_login_failure WHERE at < now() - interval '1 day'")


def body_limit(path: str) -> int:
    """21 MB for the upload route (the 20 MB file plus form overhead), 64 KB for everything else."""
    if path == "/admin/imports":
        return importer.limits()[0] + routes.UPLOAD_HEADROOM
    return MAX_FORM_BYTES


def create_admin_app(config: AdminConfig | None = None) -> FastAPI:
    cfg = config or AdminConfig.from_env()  # fail fast on missing config
    pools = Pools(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        pools.close()

    app = FastAPI(title="Realty Atlas admin", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.pools = pools
    app.add_middleware(BodyLimitMiddleware, limit_for=body_limit)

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
    def db_unavailable(_request: Request, exc: psycopg.OperationalError):
        log.error("database unavailable: %s", type(exc).__name__)  # never the message
        return JSONResponse({"error": "service_unavailable"}, status_code=503)

    def current_admin(request: Request) -> Admin:
        token = request.cookies.get(COOKIE)
        if token:
            with pools.auth() as conn:
                row = conn.execute(
                    "SELECT s.admin_name, u.db_role, s.csrf_token FROM admin_session s "
                    "JOIN admin_user u ON u.name = s.admin_name AND u.active "
                    "WHERE s.token_hash=%s AND s.expires_at > now()",
                    (_token_hash(token),),
                ).fetchone()
            if row:
                return Admin(*row)
        raise HTTPException(401, "not signed in")

    Authed = Annotated[Admin, Depends(current_admin)]

    async def require_csrf(request: Request, admin: Authed) -> Admin:
        supplied = request.headers.get("x-csrf-token")
        if supplied is None:
            supplied = (await request.form()).get("csrf_token")
        if not supplied or not secrets.compare_digest(str(supplied), admin.csrf_token):
            raise HTTPException(403, "bad csrf token")
        return admin

    Guarded = Annotated[Admin, Depends(require_csrf)]

    app.include_router(routes.build_router(pools, current_admin, require_csrf, TEMPLATES))
    app.include_router(pilot.build_router(pools, current_admin, require_csrf, TEMPLATES))
    app.include_router(analytics_admin.build_router(pools, current_admin))

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/admin/login", response_class=HTMLResponse)
    def login_form(request: Request):
        # No CSRF token here: the form has no session yet; the cookie is SameSite=Strict.
        return TEMPLATES.TemplateResponse(request, "login.html", {})

    @app.post("/admin/login")
    def login(
        request: Request,
        username: Annotated[str, Form()] = "",
        password: Annotated[str, Form()] = "",
        totp: Annotated[str, Form()] = "",
    ):
        ip = request.client.host if request.client else "unknown"
        user = username.strip().lower()[:64]
        with pools.auth() as conn:
            by_ip, by_user = _failures(conn, ip, user)
            if by_ip >= MAX_FAILURES or by_user >= MAX_FAILURES:
                return JSONResponse(
                    {"error": "too_many_attempts"}, status_code=429, headers={"Retry-After": "900"}
                )
            row = conn.execute(
                "SELECT pw_hash, totp_secret_enc, active, last_totp_step FROM admin_user "
                "WHERE name=%s",
                (user,),
            ).fetchone()
            password_ok = auth.check_password(row[0] if row else None, password)
            step = None
            if row and row[2] and password_ok:
                secret = auth.decrypt_secret(cfg.totp_key, row[1])
                step = auth.matching_totp_step(secret, totp, cfg.clock())
            if step is not None:  # atomic: a step is spendable once
                claimed = conn.execute(
                    "UPDATE admin_user SET last_totp_step=%s WHERE name=%s AND last_totp_step < %s "
                    "RETURNING name",
                    (step, user, step),
                ).fetchone()
                step = step if claimed else None
            if step is None:
                _record_failure(conn, ip, user)
                return JSONResponse({"error": "invalid_credentials"}, status_code=401)
            conn.execute("DELETE FROM admin_session WHERE expires_at < now()")
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO admin_session(token_hash, admin_name, csrf_token, ip, expires_at) "
                f"VALUES (%s,%s,%s,%s, now() + interval '{SESSION_HOURS} hours')",
                (_token_hash(token), user, csrf, ip),
            )
        response = RedirectResponse("/admin/", status_code=303)
        response.set_cookie(
            COOKIE,
            token,
            max_age=SESSION_HOURS * 3600,
            httponly=True,
            secure=True,
            samesite="strict",
            path="/admin",
        )
        return response

    @app.get("/admin/", response_class=HTMLResponse)
    def home(request: Request, admin: Authed):
        try:
            with pools.as_admin(admin.db_role) as conn:
                stats = home_stats(conn)
        except PoolTimeout:
            stats = None  # the page still opens (sign-out, navigation) when the admin database role is not configured
        ctx = {"admin": admin.name, "csrf_token": admin.csrf_token, "stats": stats}
        return TEMPLATES.TemplateResponse(request, "home.html", ctx)

    @app.get("/admin/session")
    def session(admin: Authed) -> dict:
        return {"admin": admin.name, "csrf_token": admin.csrf_token}

    @app.get("/admin/whoami")
    def whoami(admin: Authed) -> dict:
        with pools.as_admin(admin.db_role) as conn:
            return {"session_user": conn.execute("SELECT session_user").fetchone()[0]}

    @app.post("/admin/logout")
    def logout(request: Request, admin: Guarded):
        with pools.auth() as conn:
            conn.execute(
                "DELETE FROM admin_session WHERE token_hash=%s",
                (_token_hash(request.cookies.get(COOKIE, "")),),
            )
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(COOKIE, path="/admin")
        return response

    @app.post("/admin/contacts/{contact_id}/reveal")
    def reveal_contact(contact_id: int, admin: Guarded, reason: Annotated[str, Form()] = ""):
        reason = reason.strip()
        if not reason:
            raise HTTPException(400, "a reason is required to read a contact")
        with pools.as_admin(admin.db_role) as conn:
            try:
                value = conn.execute(
                    "SELECT pii.read_contact(%s, %s)", (contact_id, reason)
                ).fetchone()[0]
            except psycopg.errors.RaiseException as exc:
                raise HTTPException(404, "unknown contact") from exc
        return JSONResponse({"value": value}, headers={"Cache-Control": "no-store"})

    return app


def app_factory() -> FastAPI:
    """uvicorn entry point: `uvicorn atlas_platform.admin.app:app_factory --factory`."""
    return create_admin_app()
