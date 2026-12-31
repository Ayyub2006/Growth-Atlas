"""Reference-data downloads: original files stored on disk by content hash and recorded in the `document` table.

Government hosts are fetched from the Mac's Indian connection, every other host through the US VPN. A block or challenge page is
refused and never stored; nothing is solved or bypassed. Redirects are followed by hand: every hop must stay on the chosen route
and away from internal addresses. One file per call, polite pacing is the caller's job.
"""

from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from atlas_engine.blocks import classify
from atlas_engine.browser import _system_resolver, is_internal_host, resolves_internal

GOV_SUFFIXES = (".gov.in", ".nic.in", ".rbi.org.in", ".nhb.org.in")
GOV_HOSTS = ("rbi.org.in", "nhb.org.in")
DEFAULT_MAX_BYTES = 200 * 1024 * 1024
MAX_REDIRECTS = 5
CHALLENGE_PEEK = 6000
FILE_SUFFIXES = {".pdf", ".xlsx", ".xls", ".csv", ".zip", ".gz", ".json", ".docx", ".doc"}


class DocumentRefused(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


@dataclass(frozen=True)
class Document:
    id: int
    source: str
    url: str
    sha256: str
    bytes: int
    content_type: str
    path: str
    route: str
    status: int
    final_url: str = ""


def route_for(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return "direct" if host.endswith(GOV_SUFFIXES) or host in GOV_HOSTS else "vpn"


def _extension(content_type: str, url: str) -> str:
    suffix = Path(urlsplit(url).path).suffix.lower()
    if suffix and len(suffix) <= 6:
        return suffix
    return mimetypes.guess_extension(content_type.split(";")[0].strip()) or ".bin"


async def _download(
    client: httpx.AsyncClient, url: str, route: str, max_bytes: int, resolver=_system_resolver
) -> tuple[bytes, str, int, str]:
    """(body, content type, status, final url) after following redirects by hand."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        async with client.stream("GET", current, follow_redirects=False) as response:
            location = response.headers.get("location")
            if 300 <= response.status_code < 400 and location:
                target = urljoin(current, location)
                host = (urlsplit(target).hostname or "").lower()
                if is_internal_host(host):
                    raise DocumentRefused("redirect_internal", target)
                if route_for(target) != route:
                    raise DocumentRefused("redirect_route_changed", target)
                if route == "direct" and await resolves_internal(
                    host, resolver
                ):  # the Mac resolves direct hosts itself; the VPN proxy resolves the rest
                    raise DocumentRefused("redirect_internal", target)
                current = target
                continue
            head, chunks, size = b"", [], 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise DocumentRefused("too_large", f"more than {max_bytes} bytes")
                if len(head) < CHALLENGE_PEEK:
                    head += chunk[: CHALLENGE_PEEK - len(head)]
                chunks.append(chunk)
            kind = classify(response.status_code, dict(response.headers), head)
            if kind != "ok":
                raise DocumentRefused(kind, f"HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "")
            wants_file = Path(urlsplit(current).path).suffix.lower() in FILE_SUFFIXES
            if wants_file and content_type.lower().startswith("text/html"):
                raise DocumentRefused(
                    "not_a_file",
                    "an HTML page was served where a file was expected (a block or redirect page)",
                )
            return b"".join(chunks), content_type, response.status_code, current
    raise DocumentRefused("too_many_redirects", url)


async def fetch_document(
    pool,
    client: httpx.AsyncClient,
    url: str,
    *,
    source: str,
    directory: Path,
    route: str,
    max_bytes: int = DEFAULT_MAX_BYTES,
    resolver=_system_resolver,
) -> Document:
    body, content_type, status, final_url = await _download(client, url, route, max_bytes, resolver)
    digest = hashlib.sha256(body).hexdigest()
    target = directory / source / f"{digest}{_extension(content_type, final_url)}"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(body)
    async with pool.connection() as conn:
        cur = await conn.execute(
            "INSERT INTO document (source, url, sha256, bytes, content_type, path, route, status, final_url) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (url, sha256) DO UPDATE SET fetched_at = now() RETURNING id",
            (source, url, digest, len(body), content_type, str(target), route, status, final_url),
        )
        row = await cur.fetchone()
    return Document(
        row[0], source, url, digest, len(body), content_type, str(target), route, status, final_url
    )
