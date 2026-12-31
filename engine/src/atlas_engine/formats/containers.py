"""One level of gzip/zip unwrapping with bomb guards. Refusals are notes, never exceptions."""

from __future__ import annotations

import io
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import PurePosixPath

MAX_BYTES = 20_000_000
MAX_RATIO = 50
MAX_MEMBERS = 200
RATIO_CHECK_FROM = 1 << 20
CHUNK = 1 << 16


@dataclass(frozen=True)
class Part:
    name: str
    body: bytes


@dataclass(frozen=True)
class Unwrapped:
    parts: tuple[Part, ...]
    notes: tuple[str, ...]


def _refused(reason: str) -> Unwrapped:
    return Unwrapped((), (f"refused: {reason}",))


def unwrap(
    body: bytes, kind: str, *, max_bytes: int = MAX_BYTES, max_ratio: int = MAX_RATIO
) -> Unwrapped:
    try:
        if kind == "gzip":
            return _gunzip(body, max_bytes, max_ratio)
        if kind in ("zip", "xlsx"):
            return _unzip(body, max_bytes, max_ratio)
    except Exception as exc:  # noqa: BLE001 - containers are untrusted; refuse, do not raise
        return _refused(type(exc).__name__)
    return Unwrapped((Part("", body),), ())


def _gunzip(body: bytes, max_bytes: int, max_ratio: int) -> Unwrapped:
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out: list[bytes] = []
    total = 0
    try:
        for start in range(0, len(body), CHUNK):
            chunk = decompressor.decompress(body[start : start + CHUNK], max_bytes + 1 - total)
            out.append(chunk)
            total += len(chunk)
            if total > max_bytes:
                return _refused(f"decoded size over {max_bytes} bytes")
            if total >= RATIO_CHECK_FROM and total > max_ratio * (start + CHUNK):
                return _refused(f"compression ratio over {max_ratio}")
            if decompressor.eof:
                break
    except zlib.error:
        return _refused("corrupt gzip")
    if not decompressor.eof:
        return _refused("truncated gzip")
    return Unwrapped((Part("", b"".join(out)),), ())


def _safe_name(name: str) -> str:
    return PurePosixPath(name.replace("\\", "/")).name


def _unzip(body: bytes, max_bytes: int, max_ratio: int) -> Unwrapped:
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return _refused("corrupt zip")
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            return _refused(f"more than {MAX_MEMBERS} members")
        parts: list[Part] = []
        total = 0
        for info in infos:
            if info.is_dir() or info.flag_bits & 0x1:
                continue
            if info.file_size > max_bytes or total + info.file_size > max_bytes:
                return _refused("decoded size too large")
            if info.file_size >= RATIO_CHECK_FROM and info.file_size > max_ratio * max(
                1, info.compress_size
            ):
                return _refused(f"compression ratio over {max_ratio}")
            data = _read_member(archive, info, max_bytes - total)
            if data is None:
                return _refused("member larger than declared")
            total += len(data)
            name = _safe_name(info.filename)
            if name:
                parts.append(Part(name, data))
    return Unwrapped(tuple(parts), ())


def _read_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, remaining: int) -> bytes | None:
    """The central directory can lie about sizes, so count what is actually streamed."""
    chunks: list[bytes] = []
    total = 0
    with archive.open(info) as handle:
        while chunk := handle.read(CHUNK):
            total += len(chunk)
            if total > remaining:
                return None
            chunks.append(chunk)
    return b"".join(chunks)
