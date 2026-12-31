"""Console advertiser invite: issue (admin) and accept (signed-in member), under /api/v1/auth.

The invite link is `/account/accept-invite?token=...`, a console page. Issuing needs a live admin session with a fresh step-up (checked again in
members.admin_issue_advertiser_invite, which also writes the admin_write_log row). Accepting needs a signed-in plain member whose address matches the one
the admin typed; members.accept_advertiser_invite does every check and gives one answer for every refusal. Only the SHA-256 of the token is stored; the
token is returned once, to the admin who issued it, and is never logged.
"""

import secrets

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from atlas_platform.accounts.api import NoStoreRoute, _json
from atlas_platform.accounts.conn import account_conn
from atlas_platform.ads.onboard import EMAIL_RE, token_hash
from atlas_platform.members.api import _admin, _current, _same_origin
from atlas_platform.members.console_api import _limited, _write_allowed

router = APIRouter(prefix="/api/v1/auth", route_class=NoStoreRoute)
INVITE_PATH = "/account/accept-invite"


def issue_invite(request: Request, h: bytes, advertiser_id: int, email: str) -> str | None:
    """A fresh one-time invite link for this advertiser and address, or None when the advertiser is not active. Raises on a refused session."""
    token = secrets.token_urlsafe(32)
    with account_conn(request) as conn:
        ok = conn.execute(
            "SELECT members.admin_issue_advertiser_invite(%s, %s, %s, %s)",
            (h, advertiser_id, email.strip(), token_hash(token)),
        ).fetchone()[0]
    return f"{INVITE_PATH}?token={token}" if ok else None


class ReissueBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)


@router.post("/admin/pilot/advertisers/{advertiser_id}/invite")
def admin_pilot_reissue_invite(advertiser_id: int, body: ReissueBody, request: Request) -> Response:
    """A new invite link for an existing advertiser (the last one is lost or expired). Shown once; the old link for that address stops working."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    if not EMAIL_RE.match(body.email.strip()):
        return _json({"error": "bad_request", "message": "Give a valid login email."}, 400)
    with account_conn(request) as conn:
        _, h, err = _admin(conn, request, need_mfa=True)
        if err:
            return err
    url = issue_invite(request, h, advertiser_id, body.email)
    if url is None:
        return _json(
            {"error": "not_found", "message": "No active advertiser with that number."}, 404
        )
    return _json({"ok": True, "invite_url": url})


class AcceptBody(BaseModel):
    token: str = Field(min_length=20, max_length=200)


@router.post("/advertiser/invite/accept")
def advertiser_invite_accept(body: AcceptBody, request: Request) -> Response:
    """Link the signed-in member to the advertiser named by the invite. One answer for every refusal (wrong, used, expired, someone else's)."""
    if not _same_origin(request):
        return _json({"error": "bad_origin"}, 403)
    if not _write_allowed(request):
        return _limited()
    with account_conn(request) as conn:
        user, h = _current(conn, request)
        if not user:
            return _json({"error": "unauthorized"}, 401)
        result = conn.execute(
            "SELECT members.accept_advertiser_invite(%s, %s)", (h, token_hash(body.token.strip()))
        ).fetchone()[0]
    if result == "ok":
        return _json({"ok": True})
    if result == "not_member":
        return _json(
            {
                "error": "not_member",
                "message": "Admin and advertiser accounts cannot accept an invite.",
            },
            403,
        )
    return _json(
        {
            "error": "invalid_invite",
            "message": "This invite link is not valid for this account. Sign in with the email address the invite was sent to, or ask for a new link.",
        },
        400,
    )
