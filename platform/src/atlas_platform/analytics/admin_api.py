"""Admin "Audience" read APIs (Plan 3 Task 7c): JSON only, GET only, behind the admin session.

Mounted by admin/app.py. Each handler runs on a connection opened AS THE SIGNED-IN ADMIN'S OWN DB
ROLE (pools.as_admin), so the database knows who read visitor-level tables. Aggregates only: no
endpoint returns a raw event row, an id, an account or a hash.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from atlas_platform.admin.auth import Admin
from atlas_platform.analytics import reports

Days = Annotated[int, Query(ge=1, le=400)]
Weeks = Annotated[int, Query(ge=1, le=60)]


def build_router(pools, authed) -> APIRouter:
    router = APIRouter(prefix="/admin/api/analytics")
    Authed = Annotated[Admin, Depends(authed)]

    def run(admin: Admin, fn, *args) -> dict:
        with pools.as_admin(admin.db_role) as conn:
            return fn(conn, *args)

    @router.get("/traffic")
    def traffic(admin: Authed, by: Literal["page", "area", "source", "device"], days: Days = 30):
        rows = run(admin, reports.traffic, by, days)
        return {"by": by, "days": days, "note": reports.VISITORS_NOTE, "rows": rows}

    @router.get("/searches")
    def searches(admin: Authed, days: Days = 30):
        return {"days": days, **run(admin, reports.searches, days)}

    @router.get("/funnel")
    def funnel(admin: Authed, days: Days = 30):
        stages = run(admin, reports.funnel, days)
        return {"days": days, "note": reports.VISITORS_NOTE, "stages": stages}

    @router.get("/cohorts")
    def cohorts(admin: Authed, weeks: Weeks = 12):
        return {
            "weeks": weeks,
            "consented_ids_only": True,
            "cohorts": run(admin, reports.cohorts, weeks),
        }

    @router.get("/vitals")
    def vitals(admin: Authed, days: Days = 30):
        return {"days": days, "rows": run(admin, reports.vitals, days)}

    @router.get("/locality-index")
    def locality_index(admin: Authed, days: Days = 30):
        rows = run(admin, reports.locality_index, days)
        return {
            "experimental": True,  # until real traffic and abuse checks exist; nothing else reads it
            "min_visitor_days": reports.INDEX_MIN_VISITOR_DAYS,
            "days": days,
            "note": reports.VISITORS_NOTE,
            "rows": rows,
        }

    @router.get("/dnt-events")
    def dnt_events(admin: Authed, days: Days = 30):
        return {"days": days, **run(admin, reports.dnt_events, days)}

    return router
