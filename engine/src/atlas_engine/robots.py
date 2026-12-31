"""robots.txt cache. Policy: 404/410 allow; 401/403 deny; 5xx, timeout, garbage deny.

No database connection is held while talking to the network. The download is streamed,
size-capped and bounded by one overall deadline.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urljoin, urlsplit

import httpx
from protego import Protego
from psycopg_pool import AsyncConnectionPool

CACHE_TTL = timedelta(hours=24)
FAILURE_TTL = timedelta(minutes=5)
MAX_ROBOTS_BYTES = 500_000
MAX_REDIRECTS = 3
DOWNLOAD_DEADLINE = 15.0
DEFAULT_PORTS = {"http": 80, "https": 443}
COMMENT = re.compile(r"#.*$", re.MULTILINE)
DIRECTIVE = re.compile(r"(?im)^\s*(user-agent|disallow|allow|sitemap|crawl-delay)\s*:")


@dataclass(frozen=True)
class RobotsVerdict:
    allowed: bool
    crawl_delay: float | None
    reason: str
    retry_later: bool = False


def _utc_now() -> datetime:
    return datetime.now(UTC)


def host_key(url: str) -> str:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    suffix = f":{port}" if port and port != DEFAULT_PORTS.get(scheme) else ""
    return f"{scheme}://{host}{suffix}"


class RobotsCache:
    def __init__(
        self,
        pool: AsyncConnectionPool,
        client: httpx.AsyncClient,
        *,
        user_agent: str,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self._pool = pool
        self._client = client
        self._user_agent = user_agent
        self._token = user_agent.split("/")[0]
        self._clock = clock
        self._parsed: dict[str, tuple[datetime, Protego]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def can_fetch(self, url: str) -> RobotsVerdict:
        key = host_key(url)
        outcome, body, fetched_at = await self._entry(key)
        if outcome == "deny_all":
            return RobotsVerdict(False, None, "robots.txt is not available to us (401/403)")
        if outcome == "unavailable":
            return RobotsVerdict(False, None, "robots.txt unavailable, retry later", True)
        if outcome == "unparseable":
            return RobotsVerdict(False, None, "robots.txt unparseable")
        if outcome == "allow_all":
            return RobotsVerdict(True, None, "no robots.txt restrictions")
        rules = self._rules(key, body, fetched_at)
        delay = rules.crawl_delay(self._token)
        if not rules.can_fetch(url, self._token):
            return RobotsVerdict(False, delay, "disallowed by robots.txt")
        return RobotsVerdict(True, float(delay) if delay else None, "allowed by robots.txt")

    def _rules(self, key: str, body: str, fetched_at: datetime) -> Protego:
        cached = self._parsed.get(key)
        if cached is None or cached[0] != fetched_at:
            cached = (fetched_at, Protego.parse(body))
            self._parsed[key] = cached
        return cached[1]

    async def _cached(self, key: str) -> tuple[str, str, datetime] | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT outcome, body, fetched_at FROM robots_cache "
                "WHERE host_key = %s AND expires_at > %s",
                (key, self._clock()),
            )
            return await cur.fetchone()

    async def _entry(self, key: str) -> tuple[str, str, datetime]:
        if row := await self._cached(key):
            return row
        async with self._locks.setdefault(key, asyncio.Lock()):
            if row := await self._cached(key):
                return row
            status, body, outcome = await self._download(key)
            now = self._clock()
            ttl = FAILURE_TTL if outcome == "unavailable" else CACHE_TTL
            async with self._pool.connection() as conn:
                await conn.execute(
                    "INSERT INTO robots_cache (host_key, status, body, outcome, fetched_at, "
                    "expires_at) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (host_key) DO UPDATE "
                    "SET status = EXCLUDED.status, body = EXCLUDED.body, outcome = EXCLUDED.outcome, "
                    "fetched_at = EXCLUDED.fetched_at, expires_at = EXCLUDED.expires_at",
                    (key, status, body, outcome, now, now + ttl),
                )
            return outcome, body, now

    async def _download(self, key: str) -> tuple[int | None, str, str]:
        try:
            async with asyncio.timeout(DOWNLOAD_DEADLINE):
                return await self._follow(f"{key}/robots.txt")
        except (httpx.HTTPError, TimeoutError):
            return None, "", "unavailable"

    async def _follow(self, url: str) -> tuple[int | None, str, str]:
        for _ in range(MAX_REDIRECTS + 1):
            async with self._client.stream(
                "GET", url, headers={"User-Agent": self._user_agent}, follow_redirects=False
            ) as response:
                location = response.headers.get("location")
                if response.is_redirect and location:
                    target = urljoin(url, location)
                    if urlsplit(target).netloc != urlsplit(url).netloc:
                        return response.status_code, "", "unavailable"
                    url = target
                    continue
                return await self._interpret(response)
        return None, "", "unavailable"

    @staticmethod
    async def _interpret(response: httpx.Response) -> tuple[int, str, str]:
        status = response.status_code
        if status in (404, 410):
            return status, "", "allow_all"
        if status in (401, 403):
            return status, "", "deny_all"
        if status != 200:
            return status, "", "unavailable"
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            chunks.append(chunk)
            total += len(chunk)
            if total >= MAX_ROBOTS_BYTES:
                break
        text = b"".join(chunks)[:MAX_ROBOTS_BYTES].decode("utf-8", errors="replace")
        if not text.strip():
            return status, "", "allow_all"
        # Strip comments per line, splitting exactly as the parser will, so a comment can never
        # swallow a following rule. Comments often carry contact details and are not needed.
        body = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        if not DIRECTIVE.search(body):
            return status, "", "unparseable"
        return status, body, "rules"
