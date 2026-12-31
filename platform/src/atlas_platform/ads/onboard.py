"""Admin pilot tools (Plan 3 Task 6): onboard an advertiser, verify, approve and reject creatives.

Approval never bypasses a rule: the database trigger ads.ad_guard refuses an unverified RERA
number, a missing or stale QR verification and any banned claim; project ads additionally have
their QR decoded here first (ads.qr). Every state change names the acting admin in the approval
log (atlas.actor) or the ads audit log.
"""

import hashlib
import re
import secrets
from pathlib import Path

import psycopg

from atlas_platform.ads import qr

KINDS = ("project", "broker")
INVITE_DAYS = 7
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class OnboardError(ValueError):
    """Bad onboarding input (message is safe to show an admin)."""


class ApprovalBlocked(ValueError):
    """The creative may not be approved or rejected as asked (message is safe to show)."""


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def _audit(conn, actor: str, action: str, scope: str, target: int, detail: dict | None = None):
    from psycopg.types.json import Jsonb

    conn.execute(
        "INSERT INTO ads.audit_log (actor, action, scope, target_id, detail) VALUES (%s,%s,%s,%s,%s)",
        (actor, action, scope, target, Jsonb(detail or {})),
    )


def onboard_advertiser(
    conn: psycopg.Connection, *, name: str, kind: str, email: str, actor: str
) -> tuple[int, str]:
    """Create the advertiser and its owner login; return (advertiser_id, invite_token). The
    token is shown to the admin once; only its hash is stored, and it expires in 7 days."""
    name, email = name.strip(), email.strip().lower()
    if not 1 <= len(name) <= 120:
        raise OnboardError("the advertiser name must be 1 to 120 characters")
    if kind not in KINDS:
        raise OnboardError("the kind must be project or broker")
    if not EMAIL_RE.match(email):
        raise OnboardError("give a valid login email")
    if conn.execute("SELECT 1 FROM ads.advertiser_user WHERE email=%s", (email,)).fetchone():
        raise OnboardError("that login email is already registered")
    token = secrets.token_urlsafe(32)
    adv_id = conn.execute(
        "INSERT INTO ads.advertiser (name, kind) VALUES (%s, %s) RETURNING id", (name, kind)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO ads.advertiser_user (advertiser_id, email, invite_hash, invite_expires)"
        f" VALUES (%s, %s, %s, now() + interval '{INVITE_DAYS} days')",
        (adv_id, email, token_hash(token)),
    )
    _audit(conn, actor, "onboard", "advertiser", adv_id, {"kind": kind})
    return adv_id, token


def _ad(conn, ad_id: int):
    row = conn.execute(
        "SELECT kind, status FROM ads.ad WHERE id=%s FOR UPDATE", (ad_id,)
    ).fetchone()
    if row is None:
        raise ApprovalBlocked("unknown creative")
    return row


def verify_agent(conn: psycopg.Connection, ad_id: int, *, actor: str) -> None:
    """Record that an admin checked the broker's RERA agent number (broker ads only)."""
    kind, _status = _ad(conn, ad_id)
    if kind != "broker":
        raise ApprovalBlocked("only broker ads carry an agent number to verify")
    conn.execute(
        "UPDATE ads.ad SET agent_verified_at = now(), agent_verified_by = %s WHERE id=%s",
        (actor, ad_id),
    )
    _audit(conn, actor, "verify_agent", "ad", ad_id)


def approve_creative(
    conn: psycopg.Connection, ad_id: int, *, actor: str, asset_dir: Path | str | None = None
) -> None:
    """submitted -> approved, only when verification passes. Raises ApprovalBlocked otherwise and
    leaves the ad untouched."""
    kind, status = _ad(conn, ad_id)
    if status != "submitted":
        raise ApprovalBlocked(f"only a submitted creative can be approved (this one is {status})")
    try:
        with conn.transaction():
            if kind == "project":
                try:
                    qr.verify_ad_qr(conn, ad_id, asset_dir)
                except qr.QrRejected as exc:
                    raise ApprovalBlocked(f"QR check failed: {exc}") from exc
            conn.execute("SELECT set_config('atlas.actor', %s, true)", (actor,))
            conn.execute(
                "UPDATE ads.ad SET status='approved', reject_reason=NULL WHERE id=%s", (ad_id,)
            )
    except psycopg.errors.RaiseException as exc:
        raise ApprovalBlocked(_message(exc)) from exc


def reject_creative(conn: psycopg.Connection, ad_id: int, *, actor: str, reason: str) -> None:
    reason = reason.strip()
    if not reason:
        raise ApprovalBlocked("a reason is required to reject a creative")
    if len(reason) > 500:
        raise ApprovalBlocked("the reason must be 500 characters or fewer")
    _kind, status = _ad(conn, ad_id)
    if status != "submitted":
        raise ApprovalBlocked(f"only a submitted creative can be rejected (this one is {status})")
    conn.execute("SELECT set_config('atlas.actor', %s, true)", (actor,))
    conn.execute(
        "UPDATE ads.ad SET status='rejected', reject_reason=%s WHERE id=%s", (reason, ad_id)
    )


def queue(conn: psycopg.Connection) -> list[dict]:
    """Submitted creatives, oldest first, with the verification state an admin needs."""
    rows = conn.execute(
        "SELECT a.id, adv.name, a.kind, a.slot, a.headline, a.body, a.cta_url, a.image_url,"
        " a.rera_project_no, a.rera_agent_no, a.rera_qr_asset, a.updated_at,"
        " ads.is_verified(a.kind, a.rera_project_no, a.agent_verified_at),"
        " a.rera_qr_verified_at IS NOT NULL, ads.policy_violations(a.headline, a.body)"
        " FROM ads.ad a JOIN ads.advertiser adv ON adv.id = a.advertiser_id"
        " WHERE a.status = 'submitted' ORDER BY a.updated_at, a.id"
    ).fetchall()
    keys = ("ad_id", "advertiser", "kind", "slot", "headline", "body", "cta_url", "image_url",
            "rera_project_no", "rera_agent_no", "rera_qr_asset", "updated_at", "verified",
            "qr_verified", "violations")  # fmt: skip
    return [dict(zip(keys, r, strict=True)) for r in rows]


def _message(exc: psycopg.Error) -> str:
    text = (exc.diag.message_primary if exc.diag else None) or "the creative cannot be approved"
    return re.sub(r"^ad \d+ ", "this creative ", text)
