"""Console admin pilot-ads views and writes added on 2026-12-10: the creative review queue and booking cancel, under /api/v1/auth.

Same path as every console admin route: same-origin (writes) -> rate limit -> live admin session with a fresh step-up -> a members.admin_* SQL function that
checks the admin and the step-up again inside the database and writes members.admin_write_log. The approve / reject / verify actions themselves stay in
console_admin_write (they run the Python approval rules on the ops role); this module only lists what is waiting. No contact, address or token is read.
"""

import psycopg
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.members.api import _admin, _same_origin
from atlas_platform.members.console_api import _limited, _write_allowed

router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)
QUEUE_STATUSES = ("submitted", "approved", "rejected", "draft", "paused", "all")


@router.get("/admin/pilot/creatives")
def admin_pilot_creatives(request: Request) -> Response:
    """Creatives by review state (default: waiting for review, oldest first; newest 100) with the full creative, verification, policy flags and history."""
    status = request.query_params.get("status", "submitted")
    if status not in QUEUE_STATUSES:
        return _json({"error": "bad_status", "message": "Unknown status."}, 400)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        rows = conn.execute("SELECT members.admin_creative_queue(%s, %s)", (h, status)).fetchone()[
            0
        ]
    return _json({"status": status, "creatives": rows})


class CancelBody(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


@router.post("/admin/pilot/bookings/{placement_id}/cancel")
def admin_pilot_cancel_booking(placement_id: int, body: CancelBody, request: Request) -> Response:
    """Release a booking: removed if it has not started, ended today if it is running. A reason is required and kept in the ads audit log."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    if not body.reason.strip():
        return _json(
            {"error": "reason_required", "message": "Say why the booking is being cancelled."}, 400
        )
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
        try:
            with conn.transaction():
                outcome = conn.execute(
                    "SELECT members.admin_cancel_booking(%s, %s, %s)",
                    (h, placement_id, body.reason),
                ).fetchone()[0]
        except (
            psycopg.errors.InvalidParameterValue
        ) as exc:  # the database's own refusal (ended, delivery records): safe to show
            return _json(
                {
                    "error": "cannot_cancel",
                    "message": (exc.diag.message_primary or "").capitalize() + ".",
                },
                409,
            )
    if outcome is None:
        return _json({"error": "not_found", "message": "Booking not found."}, 404)
    return _json({"ok": True, "outcome": outcome})
