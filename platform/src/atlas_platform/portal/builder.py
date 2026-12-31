"""Shared by the builder page and the live-preview endpoint: policy + QR + image checks and the
slot previews for the creative as it currently stands (saved values plus anything just typed or
attached)."""

import base64
import io
from pathlib import Path

import psycopg
from PIL import Image

from atlas_platform.ads import assets, qr
from atlas_platform.portal import checklist, render

FIELDS = ("slot", "headline", "body", "cta_url", "rera_project_no", "rera_agent_no")
PREVIEW_PX = 480  # an attached image is previewed as a small WebP data URI, never stored


def _data_uri(webp: bytes, *, thumb: bool) -> str:
    if thumb:
        img = Image.open(io.BytesIO(webp))
        img.thumbnail((PREVIEW_PX, PREVIEW_PX))
        out = io.BytesIO()
        img.save(out, "WEBP", quality=70, method=4)
        webp = out.getvalue()
    return "data:image/webp;base64," + base64.b64encode(webp).decode()


def _stored_bytes(asset_dir: str | None, asset: str | None) -> bytes | None:
    if not asset or not asset_dir:
        return None
    try:
        return (Path(asset_dir) / asset.rsplit("/", 1)[1]).read_bytes()
    except OSError:
        return None


def build(
    conn: psycopg.Connection,
    token: str,
    *,
    kind: str,
    advertiser: str,
    fields: dict,
    existing: dict | None,
    image: bytes | None,
    qr_image: bytes | None,
    asset_dir: str | None,
) -> dict:
    """{'checklist', 'previews', 'ready', 'draft'} for the creative as it would be saved now."""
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

    qr_state = None
    qr_src = existing.get("rera_qr_asset")
    if kind == "project":
        number = ad["rera_project_no"] or ""
        data = None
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
                    found = qr.verify_bytes(data, number)
                    qr_state = ("ok", f"QR read: {found.decoded[:80]}")
                except qr.QrRejected as exc:
                    qr_state = ("bad", str(exc))

    ad["image_url"], ad["rera_qr_asset"] = image_src, qr_src
    ad["creative_format"] = "image_text" if image_src else "text"
    violations = conn.execute(
        "SELECT portal.policy_check(%s, %s, %s)", (token, ad["headline"], ad["body"])
    ).fetchone()[0]
    known = None
    if kind == "project" and ad["rera_project_no"]:
        known = conn.execute(
            "SELECT portal.rera_known(%s, %s)", (token, ad["rera_project_no"])
        ).fetchone()[0]
    items = checklist.evaluate(
        {k: ad.get(k) for k in FIELDS}, kind, violations=violations, rera_known=known,
        qr=qr_state, image=image_state,
    )  # fmt: skip
    return {
        "checklist": items,
        "previews": render.previews(ad),
        "ready": checklist.ready(items),
        "draft": ad,
    }
