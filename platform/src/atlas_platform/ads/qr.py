"""GujRERA QR verification for project ads.

Decode the stored QR image (zxing-cpp), then require that it points at GujRERA or carries the
ad's own RERA registration number. Success writes the decoded text, the time, the asset and the
RERA number it was checked against to the ad row; ads.ad_guard refuses approval unless those still
match the ad, and the approval log records what was decoded.
"""

import io
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import zxingcpp
from PIL import Image

from atlas_platform.ads import assets

GUJRERA_HOST = "gujrera.gujarat.gov.in"
_REG_NO = re.compile(r"\b[A-Z]{2}/GJ/[A-Z0-9/\-]+", re.IGNORECASE)  # e.g. PR/GJ/AHMEDABAD/...


class QrRejected(ValueError):
    """The QR image cannot be accepted; `.reason` is a stable code, str() a readable message."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class QrResult:
    decoded: str


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text).upper()


def _is_gujrera_url(text: str) -> bool:
    try:
        u = urlparse(text.strip())
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and (host == GUJRERA_HOST or host.endswith("." + GUJRERA_HOST))


def decode(image_bytes: bytes) -> list[str]:
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as exc:  # any undecodable image is the same answer
        raise QrRejected("qr_unreadable", "the QR image could not be opened") from exc
    found = zxingcpp.read_barcodes(img.convert("RGB"), formats=zxingcpp.BarcodeFormat.QRCode)
    return [b.text for b in found if b.text]


def check_text(decoded: str, rera_no: str) -> None:
    """A URL must be a GujRERA https link; plain text must contain the ad's RERA number. Either
    way a different registration number inside the QR is a mismatch. Raises QrRejected."""
    others = {_norm(m) for m in _REG_NO.findall(decoded)} - {_norm(rera_no)}
    has_number = _norm(rera_no) in _norm(decoded)
    is_url = decoded.strip().lower().startswith(("http://", "https://"))
    if is_url:
        if not _is_gujrera_url(decoded):
            raise QrRejected("qr_not_gujrera", "the QR links outside GujRERA (https only)")
        if others and not has_number:
            raise QrRejected(
                "qr_number_mismatch",
                f"the QR names {min(others)}, not this ad's RERA number {rera_no}",
            )
        return
    if has_number and not others:
        return
    if others:
        raise QrRejected(
            "qr_number_mismatch",
            f"the QR names {min(others)}, not this ad's RERA number {rera_no}",
        )
    raise QrRejected(
        "qr_not_gujrera", "the QR is neither a GujRERA link nor does it contain the RERA number"
    )


def verify_bytes(image_bytes: bytes, rera_no: str) -> QrResult:
    texts = decode(image_bytes)
    if not texts:
        raise QrRejected("no_qr_found", "no QR code was found in the image")
    errors = []
    for text in texts:
        try:
            check_text(text, rera_no)
            return QrResult(text)
        except QrRejected as exc:
            errors.append(exc)
    raise errors[0]


def verify_ad_qr(
    conn: psycopg.Connection, ad_id: int, asset_dir: Path | str | None = None
) -> QrResult:
    """Decode the ad's QR asset and record the verification on the ad (or clear it and raise)."""
    row = conn.execute(
        "SELECT kind, rera_project_no, rera_qr_asset FROM ads.ad WHERE id = %s", (ad_id,)
    ).fetchone()
    if row is None or row[0] != "project":
        raise QrRejected("not_a_project_ad", "only project ads carry a GujRERA QR")
    _, rera_no, asset = row
    if not asset:
        raise QrRejected("no_qr_asset", "the ad has no QR image yet")
    path = assets._asset_dir(asset_dir) / asset.rsplit("/", 1)[1]
    try:
        result = verify_bytes(path.read_bytes(), rera_no)
    except (QrRejected, OSError) as exc:
        conn.execute(
            "UPDATE ads.ad SET rera_qr_decoded = NULL, rera_qr_verified_at = NULL,"
            " rera_qr_verified_asset = NULL, rera_qr_verified_for = NULL WHERE id = %s",
            (ad_id,),
        )
        if isinstance(exc, OSError):
            raise QrRejected("qr_asset_missing", "the QR image file is missing") from exc
        raise
    conn.execute(
        "UPDATE ads.ad SET rera_qr_decoded = %s, rera_qr_verified_at = now(),"
        " rera_qr_verified_asset = rera_qr_asset, rera_qr_verified_for = rera_project_no"
        " WHERE id = %s",
        (result.decoded, ad_id),
    )
    return result
