"""Ad creative images: same-origin assets only (the site CSP is img-src 'self').

Bytes are validated by magic number (PNG, JPEG, WebP; never SVG, never a URL), size-bounded,
decoded and re-encoded to WebP through a fresh image so EXIF, ICC and text chunks are dropped.
The file is named by the SHA-256 of the stored bytes, so the same upload gives the same path.
"""

import hashlib
import io
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 2 * 1024 * 1024
MAX_PX = 2400
WEBP_QUALITY = 85
URL_PREFIX = "/ad-assets/"


class AdImageError(ValueError):
    """The upload is not an acceptable ad image (the message is safe to show an admin)."""


class AssetConfigError(RuntimeError):
    pass


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _asset_dir(asset_dir: Path | str | None) -> Path:
    raw = asset_dir or os.environ.get("ATLAS_AD_ASSET_DIR")
    if not raw:
        raise AssetConfigError("ATLAS_AD_ASSET_DIR is not set")
    return Path(raw)


def _reencode(data: bytes, fmt: str, lossless: bool = False) -> bytes:
    try:
        img = Image.open(io.BytesIO(data))
        if img.format != fmt:
            raise AdImageError("file content does not match its type")
        if img.width > MAX_PX or img.height > MAX_PX:  # header check, before any pixel decode
            raise AdImageError(f"image is larger than {MAX_PX} px on a side")
        img.load()
        img = ImageOps.exif_transpose(img)  # honour orientation, then drop the tag with the rest
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        if isinstance(exc, AdImageError):
            raise
        raise AdImageError("image could not be decoded") from exc
    mode = (
        "RGBA" if "A" in img.getbands() or img.mode == "P" and "transparency" in img.info else "RGB"
    )
    clean = Image.new(mode, img.size)  # a new image carries no info, EXIF or ICC
    clean.paste(img.convert(mode))
    out = io.BytesIO()
    if lossless:  # a QR code must survive byte-exact: no lossy blur around its modules
        clean.save(out, "WEBP", lossless=True, method=4)
    else:
        clean.save(out, "WEBP", quality=WEBP_QUALITY, method=4)
    return out.getvalue()


def validated_webp(data: bytes, *, lossless: bool = False) -> bytes:
    """The clean WebP an upload would be stored as (size, type and decode checks), without storing
    it: the creative builder previews with this."""
    if len(data) > MAX_BYTES:
        raise AdImageError("image is larger than 2 MB")
    fmt = _sniff(data)
    if fmt is None:
        raise AdImageError("only PNG, JPEG or WebP images are accepted")
    return _reencode(data, fmt, lossless)


def store_ad_image(
    data: bytes, asset_dir: Path | str | None = None, *, lossless: bool = False
) -> str:
    """Validate, re-encode and store; return the `/ad-assets/<sha256>.webp` path (idempotent)."""
    webp = validated_webp(data, lossless=lossless)
    name = hashlib.sha256(webp).hexdigest() + ".webp"
    directory = _asset_dir(asset_dir)
    target = directory / name
    if not target.exists():
        directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(webp)
            os.chmod(tmp, 0o644)
            os.replace(tmp, target)  # atomic: a reader never sees a half-written file
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    return URL_PREFIX + name
