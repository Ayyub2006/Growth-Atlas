"""Crawl loop: lease, fetch, parse, discover, complete. Crash-safe and stoppable."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from psycopg_pool import AsyncConnectionPool

from atlas_engine.adapters.base import Adapter, ParsedSnapshot
from atlas_engine.config import ConsentStatus, SourceConfig, url_in_scope
from atlas_engine.fetcher import Fetcher, FetchResult
from atlas_engine.formats.drift import DriftMonitor
from atlas_engine.formats.projector import ProjectionSummary, Projector
from atlas_engine.frontier import ContactInUrl, Frontier, QueueItem
from atlas_engine.gate import Mode
from atlas_engine.metrics import RunSummary, summarize
from atlas_engine.quarantine import Quarantine
from atlas_engine.records import RecordStore
from atlas_engine.redact import redact_contacts
from atlas_engine.snapshots import SnapshotStore
from atlas_engine.urls import canonicalize, url_fingerprint

log = logging.getLogger("atlas_engine.runner")

LEASE_SECONDS = 120.0
RATE_LIMIT_RETRY = 300.0
STOP_RETRY = 3600.0
MAX_RETRY_BACKOFF = 3600.0
RETRY_BASE = 30.0
DONE_KINDS = {"not_modified", "not_found"}
STOP_KINDS = {
    "gate_denied",
    "breaker_open",
    "robots_unavailable",
    "stopped",
    "vpn_unavailable",
    "browser_unavailable",
}
ROBOTS_RETRY = 300.0
QUARANTINE_RETRY = 300.0


def clean_reason(text: str) -> str:
    """Redact first, then truncate, so a contact can never survive as a fragment."""
    return redact_contacts(text)[0][:200]


class RunRefused(Exception):
    """The run is not allowed to start for this source and mode."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class _Counters:
    def __init__(self) -> None:
        self.records_saved = 0
        self.parse_errors = 0
        self.urls_refused = 0
        self.projection = ProjectionSummary()
        self.drift_warnings = 0
        self.pages_ok = 0


class Runner:
    def __init__(
        self,
        *,
        pool: AsyncConnectionPool,
        fetcher: Fetcher,
        frontier: Frontier,
        snapshots: SnapshotStore,
        records: RecordStore,
        quarantine: Quarantine,
        projector: Projector | None = None,
        drift: DriftMonitor | None = None,
        adapters: Mapping[str, Adapter],
        clock: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] = time.monotonic,
        lease_seconds: float = LEASE_SECONDS,
        full_sweep: bool = False,
    ):
        self._full_sweep = full_sweep  # weekly: walk every page even when a page has nothing new
        self._lease_seconds = lease_seconds
        self._pool = pool
        self._fetcher = fetcher
        self._frontier = frontier
        self._snapshots = snapshots
        self._records = records
        self._quarantine = quarantine
        self._projector = projector
        self._drift = drift
        self._adapters = adapters
        self._clock = clock
        self._mono = monotonic

    async def run(
        self,
        src: SourceConfig,
        *,
        mode: Mode,
        max_items: int | None = None,
        stop: asyncio.Event | None = None,
    ) -> RunSummary:
        self._check_allowed(src, mode)
        stop = stop or asyncio.Event()
        adapter = self._adapters[src.adapter]
        lock_conn = await self._pool.getconn()
        try:
            if not await self._try_lock(lock_conn, src.id):
                raise RunRefused(f"another run is already running for source {src.id}")
            return await self._locked_run(src, mode, adapter, max_items, stop)
        finally:
            await self._unlock(lock_conn, src.id)
            await self._pool.putconn(lock_conn)

    async def _locked_run(self, src, mode, adapter, max_items, stop) -> RunSummary:
        await self._abandon_stale_runs(src.id)
        run_id = await self._start(src, mode)
        counters = _Counters()
        try:
            if mode is Mode.PROBE:
                reason = await self._probe(src, adapter, run_id, max_items, stop)
            else:
                reason = await self._full(src, adapter, run_id, max_items, stop, counters)
                await self._drift_check(src, run_id, counters)
        except BaseException:
            await self._finish(run_id, "crashed", "exception", counters)
            raise
        await self._finish(run_id, "finished", reason, counters)
        return await summarize(self._pool, run_id)

    async def _drift_check(self, src: SourceConfig, run_id: int, counters: _Counters) -> None:
        """Judge the run's markup health. Never lets a drift problem crash or hide staging data."""
        summary = counters.projection
        if self._drift is None or self._projector is None or not src.field_map:
            return
        if summary.cards == 0 and counters.pages_ok == 0:
            return  # nothing was fetched, so there is nothing to judge
        try:
            warnings = await self._drift.observe(
                src.id, run_id, summary.cards, summary.filled, summary.winners
            )
            counters.drift_warnings = len(warnings)
            if any(w.severity == "block" for w in warnings):
                await self._projector.retract_run(src, run_id)
        except Exception as exc:  # noqa: BLE001 - drift evaluation must not break the crawl
            log.error("drift_check_failed", extra={"source": src.id, "error": type(exc).__name__})

    @staticmethod
    async def _try_lock(conn, source_id: str) -> bool:
        cur = await conn.execute(
            "SELECT pg_try_advisory_lock(hashtext(current_schema() || ':run:' || %s))", (source_id,)
        )
        got = (await cur.fetchone())[0]
        await conn.commit()
        return got

    @staticmethod
    async def _unlock(conn, source_id: str) -> None:
        await conn.rollback()
        await conn.execute(
            "SELECT pg_advisory_unlock(hashtext(current_schema() || ':run:' || %s))", (source_id,)
        )
        await conn.commit()

    async def _abandon_stale_runs(self, source_id: str) -> None:
        """We hold the per-source lock, so any run still marked running was killed."""
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE run SET status = 'crashed', stopped_reason = 'abandoned', ended_at = %s "
                "WHERE source_id = %s AND status = 'running'",
                (self._clock(), source_id),
            )

    @staticmethod
    def _check_allowed(src: SourceConfig, mode: Mode) -> None:
        if src.consent in (ConsentStatus.BLOCKED, ConsentStatus.EXCLUDED):
            raise RunRefused(f"source consent is {src.consent.value}")
        if mode is Mode.FULL and src.consent is not ConsentStatus.APPROVED:
            raise RunRefused("full runs need consent: approved; use probe mode")

    async def _probe(self, src, adapter, run_id, max_items, stop) -> str:
        limit = min(max_items or src.probe_max, src.probe_max)
        for url in list(adapter.seeds(src))[:limit]:
            if stop.is_set():
                return "stopped"
            result = await self._fetcher.fetch(src, url, stop)
            await self._log(run_id, src, url, result)
            if result.kind == "blocked":
                return "blocked"
            if result.kind in STOP_KINDS:
                return result.kind
        return "probe_complete"

    async def _full(self, src, adapter, run_id, max_items, stop, counters) -> str:
        for url in adapter.seeds(src):
            try:
                await self._frontier.add(src.id, url)
            except ContactInUrl:
                counters.urls_refused += 1
        processed = 0
        while True:
            if stop.is_set():
                return "stopped"
            if max_items is not None and processed >= max_items:
                return "max_items"
            await self._frontier.reclaim_expired()
            room = (
                src.concurrency
                if max_items is None
                else min(src.concurrency, max_items - processed)
            )
            items = await self._frontier.lease(
                src.id, room, self._lease_seconds, worker_id=f"run{run_id}"
            )
            if not items:
                return "queue_empty"
            stops = await asyncio.gather(
                *(self._process(src, adapter, run_id, item, counters, stop) for item in items)
            )
            processed += len(items)
            if reason := next((s for s in stops if s), None):
                return reason

    async def _process(self, src, adapter, run_id, item: QueueItem, counters, stop) -> str | None:
        if not url_in_scope(
            src, item.url
        ):  # the decision file scopes this source: never fetch outside it
            await self._frontier.fail(item.id, retry_in=None, reason="out_of_scope")
            return None
        heartbeat = asyncio.create_task(self._heartbeat(item))
        try:
            result = await self._fetcher.fetch(src, item.url, stop)
        finally:
            heartbeat.cancel()
        await self._log(run_id, src, item.url, result)
        kind = result.kind
        if kind == "ok":
            await self._handle_ok(src, adapter, item, result, counters, run_id)
        elif kind in DONE_KINDS:
            await self._complete(src, item)
        elif kind in STOP_KINDS:
            retry = {"stopped": 0.0, "robots_unavailable": ROBOTS_RETRY}.get(kind, STOP_RETRY)
            await self._frontier.release(item.id, retry_in=retry)
            return kind
        elif kind == "blocked":
            await self._frontier.fail(item.id, retry_in=None, reason="blocked")
            return "blocked"
        elif kind == "extract_failed":
            await self._extract_failed(src, item, result)
        elif kind == "other":
            await self._unsupported(src, item, result)
        elif kind == "rate_limited":
            await self._frontier.fail(item.id, retry_in=RATE_LIMIT_RETRY, reason="rate_limited")
        elif kind in ("server_error", "error"):
            delay = min(RETRY_BASE * 2 ** (item.attempts - 1), MAX_RETRY_BACKOFF)
            await self._frontier.fail(item.id, retry_in=delay, reason=clean_reason(result.reason))
        else:
            await self._frontier.fail(
                item.id, retry_in=None, reason=clean_reason(f"{kind}: {result.reason}")
            )
        return None

    async def _heartbeat(self, item: QueueItem) -> None:
        """Keep the lease alive while a slow fetch or a long rate-limit wait is in progress."""
        while True:
            await asyncio.sleep(self._lease_seconds / 3)
            await self._frontier.extend(item.id, self._lease_seconds)

    async def _extract_failed(self, src, item: QueueItem, result: FetchResult) -> None:
        if await self._quarantine_row(src, item, None, "extract", result.reason, ""):
            timeout = result.reason.startswith("worker exceeded")
            delay = (
                min(RETRY_BASE * 2 ** (item.attempts - 1), MAX_RETRY_BACKOFF) if timeout else None
            )
            await self._frontier.fail(item.id, retry_in=delay, reason="extract_failed")
        else:
            await self._frontier.release(item.id, retry_in=QUARANTINE_RETRY)

    async def _unsupported(self, src, item: QueueItem, result: FetchResult) -> None:
        """A body we do not store is quarantined with its reason, never dropped silently."""
        if await self._quarantine_row(src, item, None, "extract", result.reason, ""):
            await self._frontier.fail(item.id, retry_in=None, reason=clean_reason(result.reason))
        else:
            await self._frontier.release(item.id, retry_in=QUARANTINE_RETRY)

    async def _quarantine_row(self, src, item, sha, stage, error_code, detail) -> bool:
        """Write the quarantine row. False means the row could not be written."""
        try:
            await self._quarantine.add(
                source_id=src.id,
                url=item.url,
                snapshot_sha256=sha,
                stage=stage,
                error_code=error_code,
                detail=detail,
            )
        except Exception as exc:  # noqa: BLE001 - quarantine is the last resort; report and retry
            log.error("quarantine_failed", extra={"source": src.id, "error": type(exc).__name__})
            return False
        return True

    def _stops_on_no_new(self, src) -> bool:
        return bool(src.options.get("stop_when_no_new")) and not self._full_sweep

    async def _guarded(self, stage, src, item, sha, make, counters):
        """Run one stage. Any failure is quarantined. Returns (value, quarantine_ok)."""
        try:
            return await make(), True
        except Exception as exc:  # noqa: BLE001 - adapters are untrusted; a bug must not stop the crawl
            counters.parse_errors += 1
            log.error(
                "stage_failed",
                extra={"source": src.id, "stage": stage, "error": type(exc).__name__},
            )
            return None, await self._quarantine_row(
                src, item, sha, stage, type(exc).__name__, str(exc)
            )

    async def _handle_ok(self, src, adapter, item, result: FetchResult, counters, run_id) -> None:
        counters.pages_ok += 1
        sha = result.snapshot.sha256
        raw = await self._snapshots.read(result.snapshot)
        parsed = ParsedSnapshot(
            src.id,
            result.final_url or item.url,
            result.status,
            raw,
            result.snapshot.content_type,
            sha,
            self._clock(),
            result.snapshot.sniffed_kind,
        )

        async def parse():
            return list(adapter.parse(parsed, src))

        novel = True  # with options.stop_when_no_new, a page with no listing we have not stored ends its pagination chain

        async def discover():
            if not novel:
                return
            await self._enqueue(src, item, list(adapter.discover(parsed, src)), counters)

        records, q_parse = await self._guarded("parse", src, item, sha, parse, counters)
        q_store = True
        if records and self._stops_on_no_new(src):
            novel = await self._records.count_new_listings(src.id, records) > 0
        if records is not None:

            async def store():
                counters.records_saved += await self._records.save(records)

            _, q_store = await self._guarded("store", src, item, sha, store, counters)
        q_project = True
        if records is not None and q_store and self._projector is not None and src.field_map:

            async def project():
                counters.projection.merge(
                    await self._projector.project_snapshot(
                        src, sha, adapter.version, run_id=run_id, url=parsed.url
                    )
                )

            _, q_project = await self._guarded("project", src, item, sha, project, counters)
        _, q_discover = await self._guarded("discover", src, item, sha, discover, counters)
        if q_parse and q_store and q_project and q_discover:
            await self._complete(src, item)
        else:
            await self._frontier.release(item.id, retry_in=QUARANTINE_RETRY)

    async def _enqueue(self, src, item: QueueItem, urls, counters) -> None:
        for url in urls:
            try:
                canonical = canonicalize(url)
            except ValueError:
                continue
            if item.depth + 1 > src.max_depth:
                continue
            if urlsplit(canonical).hostname not in src.hosts or not url_in_scope(src, canonical):
                continue
            try:
                await self._frontier.add(
                    src.id, canonical, depth=item.depth + 1, priority=item.priority
                )
            except ContactInUrl:
                counters.urls_refused += 1

    async def _complete(self, src, item: QueueItem) -> None:
        hours = src.options.get("revisit_hours")
        await self._frontier.complete(
            item.id, revisit_after=timedelta(hours=hours) if hours else None
        )

    async def _start(self, src: SourceConfig, mode: Mode) -> int:
        async with self._pool.connection() as conn:
            row = await (
                await conn.execute(
                    "INSERT INTO run (source_id, mode, started_at) VALUES (%s, %s, %s) RETURNING id",
                    (src.id, mode.value, self._clock()),
                )
            ).fetchone()
        return row[0]

    async def _finish(self, run_id: int, status: str, reason: str, counters: _Counters) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE run SET ended_at = %s, status = %s, stopped_reason = %s, "
                "records_saved = %s, parse_errors = %s, urls_refused = %s, projected = %s, "
                "drift_warnings = %s WHERE id = %s",
                (
                    self._clock(),
                    status,
                    reason,
                    counters.records_saved,
                    counters.parse_errors,
                    counters.urls_refused,
                    counters.projection.projected,
                    counters.drift_warnings,
                    run_id,
                ),
            )

    async def _log(self, run_id: int, src: SourceConfig, url: str, result: FetchResult) -> None:
        parts = urlsplit(url)
        t = result.timings
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO request_log (run_id, source_id, host, url_fp, path, status, kind, "
                "wait_ms, ttfb_ms, total_ms, bytes, error, at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    run_id,
                    src.id,
                    parts.hostname or "",
                    url_fingerprint(url),
                    redact_contacts(parts.path or "/")[0],
                    result.status,
                    result.kind,
                    t.wait_ms,
                    t.ttfb_ms,
                    t.total_ms,
                    t.bytes,
                    None if result.kind == "ok" else clean_reason(result.reason),
                    self._clock(),
                ),
            )
