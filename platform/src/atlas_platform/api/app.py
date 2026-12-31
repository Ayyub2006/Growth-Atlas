"""Public read-only API (Plan 2 Task 3).

Connects as a LOGIN role that is a member of atlas_public, so it can read only the `published`
schema. Connections come from a bounded pool (max 10, 2 s wait; see DATA_CONTRACT.md for the
Postgres connection budget), are read-only and carry a statement timeout. A database that is down
or a pool that cannot hand out a connection is a 503 `{"error": "service_unavailable"}` with no
detail (a DSN, password or traceback must never reach a client or a log line).
"""

import logging
import os
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from atlas_platform.accounts import api as accounts_api
from atlas_platform.accounts import mailgun, mailgun_webhook
from atlas_platform.ads import api as ads_api
from atlas_platform.ads import tokens as ad_tokens
from atlas_platform.analytics import api as analytics_api
from atlas_platform.api import routes
from atlas_platform.members import api as members_api
from atlas_platform.members import console_admin_read as members_console_admin_read
from atlas_platform.members import console_admin_write as members_console_admin_write
from atlas_platform.members import console_api as members_console_api
from atlas_platform.members import console_invite as members_console_invite
from atlas_platform.members import console_leads as members_console_leads
from atlas_platform.members import console_pilot as members_console_pilot
from atlas_platform.members import console_portal as members_console_portal
from atlas_platform.members import console_reports as members_console_reports

log = logging.getLogger("atlas.api")
ConnFactory = Callable[[], Iterator[psycopg.Connection]]
_OPTIONS = "-c default_transaction_read_only=on -c statement_timeout=5000"
POOL_MIN, POOL_MAX, POOL_TIMEOUT_S = 1, 10, 2.0  # DATA_CONTRACT.md connection budget: API 10


def _open_pool() -> ConnectionPool:
    dsn = os.environ.get("API_DATABASE_URL")
    if not dsn:
        raise RuntimeError("API_DATABASE_URL is not set (login role in atlas_public)")
    return ConnectionPool(
        dsn,
        min_size=POOL_MIN,
        max_size=POOL_MAX,
        timeout=POOL_TIMEOUT_S,
        kwargs={"autocommit": True, "options": _OPTIONS},
        open=True,  # does not wait: an unreachable database surfaces as a 503 per request
    )


from atlas_platform.commercial import commercial_live


def commercial_gate() -> None:
    """Read per request (not at import) so the switch can flip with a restart and tests can set it."""
    if not commercial_live():
        raise HTTPException(403, "not available yet")


def create_app(conn_factory: ConnFactory | None = None) -> FastAPI:
    # fail fast at startup (missing env), not on the first request
    if conn_factory is None:
        ad_tokens.key()  # fail fast: ads need ATLAS_AD_TOKEN_KEY
    if os.environ.get("ATLAS_MAIL_TRANSPORT") == "mailgun":
        mailgun.require_signing_key()  # fail fast: the delivery webhook cannot be verified without it
    pool = None if conn_factory else _open_pool()

    def default_factory() -> Iterator[psycopg.Connection]:
        with pool.connection() as conn:
            yield conn

    factory = conn_factory or default_factory

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        if pool is not None:
            pool.close()

    app = FastAPI(title="Realty Atlas public API", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.pool = pool

    def get_conn() -> Iterator[psycopg.Connection]:
        yield from factory()

    app.dependency_overrides[routes.get_conn] = get_conn
    app.include_router(routes.router)
    # Data-public scope: ads, visitor accounts (signup, OTP, alerts, leads) and their mail webhook answer only when
    # COMMERCIAL_LIVE=true. Analytics page views stay on (data-site behaviour, consent-gated).
    app.include_router(ads_api.router, dependencies=[Depends(commercial_gate)])
    app.include_router(ads_api.feed_router)  # the page feed answers quietly with house slots while commerce is off
    app.include_router(accounts_api.router, dependencies=[Depends(commercial_gate)])
    app.include_router(analytics_api.router)
    app.include_router(members_console_api.router)  # console steps 3-4: advertiser leads/creatives, audited admin writes
    app.include_router(members_console_admin_read.router)  # console: old admin read pages (slice A)
    app.include_router(members_console_admin_write.router)  # console: old admin writes via the ops role (slice B)
    app.include_router(members_console_invite.router)  # console: advertiser invite issue / accept
    app.include_router(members_console_pilot.router)  # console: creative review queue, booking cancel
    app.include_router(members_console_leads.router)  # console: advertiser lead search, bulk status, filtered CSV
    app.include_router(members_console_reports.router)  # console: advertiser analytics and CSV
    app.include_router(members_console_portal.router)  # console: advertiser funnel, builder, leads.csv (slice C)
    app.include_router(members_api.router)  # sign-up and sign-in: its own switch (MEMBERS_REGISTRATION=closed), not the commercial gate
    # account mail receipts: with accounts off no mail is sent, so the signed webhook is refused too
    app.include_router(mailgun_webhook.router, dependencies=[Depends(commercial_gate)])

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    # PoolTimeout, PoolClosed and TooManyRequests are all OperationalError subclasses.
    @app.exception_handler(psycopg.OperationalError)
    def db_unavailable(_request: Request, exc: psycopg.OperationalError) -> JSONResponse:
        log.error("database unavailable: %s", type(exc).__name__)  # never log the message
        return JSONResponse({"error": "service_unavailable"}, status_code=503)

    return app


def app_factory() -> FastAPI:
    """uvicorn entry point: `uvicorn atlas_platform.api.app:app_factory --factory`."""
    return create_app()
