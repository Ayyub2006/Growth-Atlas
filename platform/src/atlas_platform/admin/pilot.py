"""Admin pilot tools (Plan 3 Task 6) under /admin/pilot/*: onboard advertisers, review and approve
creatives, book guaranteed weeks, see every funnel, and read the launch-gate checklist.

Same pattern as the other admin screens: every handler runs on the signed-in admin's own DB role
(Pools.as_admin), every POST needs the CSRF token, and every change names the admin. The rules
themselves (verification before approval, one buyer per guaranteed week) live in the database and
in ads/onboard.py, ads/booking.py; these handlers only translate them to screens.
"""

import logging
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from atlas_platform.admin import routes
from atlas_platform.admin.auth import Admin
from atlas_platform.ads import SLOTS, booking, launch_gate, onboard, reporting, serving

log = logging.getLogger("atlas.admin")
RANGE_DEFAULT_DAYS = 28
RANGE_MAX_DAYS = 366


def build_router(pools, authed, guarded, templates) -> APIRouter:
    router = APIRouter(prefix="/admin/pilot")
    Authed = Annotated[Admin, Depends(authed)]
    Guarded = Annotated[Admin, Depends(guarded)]

    def render(request: Request, name: str, admin: Admin, conn, status_code: int = 200, **ctx):
        ctx |= {
            "admin": admin.name,
            "csrf_token": admin.csrf_token,
            "refresh": routes.latest_refresh(conn),
            "pilot": True,
        }
        return templates.TemplateResponse(request, name, ctx, status_code=status_code)

    @router.get("/", response_class=HTMLResponse)
    def home(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            counts = conn.execute(
                "SELECT (SELECT count(*) FROM ads.advertiser),"
                " (SELECT count(*) FROM ads.ad WHERE status = 'submitted'),"
                " (SELECT count(*) FROM ads.placement WHERE during @> (now() AT TIME ZONE 'Asia/Kolkata')::date)"
            ).fetchone()
            gate = launch_gate.checks(conn)
            return render(request, "pilot_home.html", admin, conn, counts=counts, gate=gate,
                          ready=all(c["ok"] for c in gate))  # fmt: skip

    # -- advertisers ----------------------------------------------------------------------------
    def advertisers_page(request, admin, conn, status_code=200, **ctx):
        rows = conn.execute(
            "SELECT a.id, a.name, a.kind, a.status, u.email,"
            " CASE WHEN u.invite_hash IS NOT NULL THEN 'invited' WHEN u.pw_hash IS NULL THEN 'none'"
            "      ELSE 'active' END,"
            " (SELECT count(*) FROM ads.ad d WHERE d.advertiser_id = a.id)"
            " FROM ads.advertiser a LEFT JOIN ads.advertiser_user u ON u.advertiser_id = a.id"
            " AND u.role = 'owner' ORDER BY a.id"
        ).fetchall()
        return render(request, "pilot_advertisers.html", admin, conn, status_code=status_code,
                      advertisers=rows, **ctx)  # fmt: skip

    @router.get("/advertisers", response_class=HTMLResponse)
    def advertisers(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            return advertisers_page(request, admin, conn)

    @router.post("/advertisers")
    def onboard_advertiser(
        request: Request,
        admin: Guarded,
        name: Annotated[str, Form()] = "",
        kind: Annotated[str, Form()] = "",
        email: Annotated[str, Form()] = "",
    ):
        with pools.as_admin(admin.db_role) as conn:
            try:
                with routes.manual_tx(conn):
                    _adv_id, token = onboard.onboard_advertiser(
                        conn, name=name, kind=kind, email=email, actor=admin.name
                    )
            except onboard.OnboardError as exc:
                raise HTTPException(400, str(exc)) from exc
            return advertisers_page(
                request, admin, conn, invite_url=f"/advertiser/setup?token={token}",
                invited=name.strip(), invited_email=email.strip().lower(),
            )  # fmt: skip

    # -- creatives -------------------------------------------------------------------------------
    def creatives_page(request, admin, conn, status_code=200, **ctx):
        return render(request, "pilot_creatives.html", admin, conn, status_code=status_code,
                      queue=onboard.queue(conn), **ctx)  # fmt: skip

    @router.get("/creatives", response_class=HTMLResponse)
    def creatives(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            return creatives_page(request, admin, conn)

    def decide(request, admin, ad_id, action):
        """Run one approval-queue action; a refusal re-renders the queue with the reason (409)."""
        with pools.as_admin(admin.db_role) as conn:
            try:
                with routes.manual_tx(conn):
                    action(conn)
            except onboard.ApprovalBlocked as exc:
                return creatives_page(request, admin, conn, status_code=409, error=str(exc),
                                      error_ad=ad_id)  # fmt: skip
        return RedirectResponse("/admin/pilot/creatives", status_code=303)

    @router.post("/creatives/{ad_id}/verify-agent")
    def verify_agent(
        request: Request, ad_id: int, admin: Guarded, confirm: Annotated[str, Form()] = ""
    ):
        if confirm != "yes":
            raise HTTPException(400, "confirm that you checked the RERA agent number")
        return decide(request, admin, ad_id,
                      lambda c: onboard.verify_agent(c, ad_id, actor=admin.name))  # fmt: skip

    @router.post("/creatives/{ad_id}/approve")
    def approve(request: Request, ad_id: int, admin: Guarded):
        return decide(request, admin, ad_id,
                      lambda c: onboard.approve_creative(c, ad_id, actor=admin.name))  # fmt: skip

    @router.post("/creatives/{ad_id}/reject")
    def reject(request: Request, ad_id: int, admin: Guarded, reason: Annotated[str, Form()] = ""):
        return decide(request, admin, ad_id,
                      lambda c: onboard.reject_creative(c, ad_id, actor=admin.name, reason=reason))  # fmt: skip

    # -- bookings --------------------------------------------------------------------------------
    def bookings_page(request, admin, conn, status_code=200, **ctx):
        placements = conn.execute(
            "SELECT p.id, p.page_path, p.slot, p.lane, lower(p.during), upper(p.during), adv.name,"
            " a.headline, li.priority FROM ads.placement p JOIN ads.ad a ON a.id = p.ad_id"
            " JOIN ads.advertiser adv ON adv.id = a.advertiser_id"
            " LEFT JOIN ads.line_item li ON li.id = p.line_item_id"
            " ORDER BY lower(p.during) DESC, p.id DESC LIMIT 200"
        ).fetchall()
        approved = conn.execute(
            "SELECT a.id, adv.name, a.headline, a.slot FROM ads.ad a"
            " JOIN ads.advertiser adv ON adv.id = a.advertiser_id WHERE a.status = 'approved'"
            " ORDER BY adv.name, a.id"
        ).fetchall()
        holds = conn.execute(
            "SELECT page_path, slot, lane, week_start, holder, expires_at FROM ads.booking_hold"
            " WHERE expires_at > now() ORDER BY expires_at"
        ).fetchall()
        return render(request, "pilot_bookings.html", admin, conn, status_code=status_code,
                      placements=placements, approved=approved, holds=holds, slots=SLOTS, **ctx)  # fmt: skip

    @router.get("/bookings", response_class=HTMLResponse)
    def bookings(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            return bookings_page(request, admin, conn)

    @router.post("/bookings")
    def book(
        request: Request,
        admin: Guarded,
        ad_id: Annotated[int, Form()],
        page: Annotated[str, Form()],
        start: Annotated[str, Form()],
        lane: Annotated[int, Form()] = 0,
        weeks: Annotated[int, Form()] = 1,
    ):
        try:
            start_day = date.fromisoformat(start)
        except ValueError as exc:
            raise HTTPException(400, "the start date must look like 2027-01-31") from exc
        with pools.as_admin(admin.db_role) as conn:
            try:
                with routes.manual_tx(conn):
                    booking.book(conn, ad_id, page.strip().strip("/").lower(), lane, start_day,
                                 weeks, admin.name)  # fmt: skip
            except booking.BookingConflict as exc:
                return bookings_page(request, admin, conn, status_code=409, error=str(exc))
            except booking.BookingError as exc:
                return bookings_page(request, admin, conn, status_code=400, error=str(exc))
        return RedirectResponse("/admin/pilot/bookings", status_code=303)

    # -- funnels and launch gate ----------------------------------------------------------------
    @router.get("/funnels", response_class=HTMLResponse)
    def funnels(request: Request, admin: Authed):
        qs = request.query_params
        try:
            to = date.fromisoformat(qs["to"]) if qs.get("to") else serving.today_ist()
            frm = (date.fromisoformat(qs["from"]) if qs.get("from")
                   else to - timedelta(days=RANGE_DEFAULT_DAYS - 1))  # fmt: skip
        except ValueError as exc:
            raise HTTPException(400, "dates must look like 2027-01-31") from exc
        if frm > to or (to - frm).days >= RANGE_MAX_DAYS:
            raise HTTPException(400, f"choose a range of 1 to {RANGE_MAX_DAYS} days")
        with pools.as_admin(admin.db_role) as conn:
            rows = reporting.funnel(conn, frm, to)
            return render(request, "pilot_funnels.html", admin, conn, rows=rows, frm=frm, to=to)

    @router.get("/launch", response_class=HTMLResponse)
    def launch(request: Request, admin: Authed):
        with pools.as_admin(admin.db_role) as conn:
            gate = launch_gate.checks(conn)
            return render(request, "pilot_launch.html", admin, conn, gate=gate,
                          ready=all(c["ok"] for c in gate))  # fmt: skip

    return router
