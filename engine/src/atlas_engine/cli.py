"""atlas-engine command line."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import shutil
import signal
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from atlas_engine.adapters.registry import ADAPTERS
from atlas_engine.config import ConsentStatus, Settings, SourceConfig, load_sources
from atlas_engine.db import create_pool, migrate
from atlas_engine.engine import Engine, open_engine
from atlas_engine.export import export_bundle, verify_bundle
from atlas_engine.formats.project_batch import load_search_csv, project_gujrera
from atlas_engine.formats.project_gujrera import ProjectContext
from atlas_engine.formats.values.vocab import load_vocab
from atlas_engine.gate import Mode
from atlas_engine.geo.resolve import load_geo
from atlas_engine.gujrera_export import load_day, write_daily_csv
from atlas_engine.logs import configure_logging
from atlas_engine.reparse import reparse
from atlas_engine.replay import replay_quarantine
from atlas_engine.retention import prune_request_log
from atlas_engine.runner import RunRefused
from atlas_engine.vpn import vpn_ready

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="PropertyAtlas collection engine",
)
source_app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False, help="Source state")
app.add_typer(source_app, name="source")
quarantine_app = typer.Typer(
    no_args_is_help=True, pretty_exceptions_enable=False, help="Quarantine"
)
app.add_typer(quarantine_app, name="quarantine")

DEFAULT_BUNDLE_DIR = Path("bundles")
EXIT_REFUSED = 2
EXIT_DISK = 3


def _fail(message: str, code: int = EXIT_REFUSED) -> None:
    typer.echo(message)
    raise typer.Exit(code)


def _settings() -> Settings:
    try:
        return Settings.from_env()
    except ValueError as exc:
        _fail(f"configuration error: {exc}")


def _source(settings: Settings, source_id: str) -> SourceConfig:
    sources = load_sources(settings.sources_dir)
    if source_id not in sources:
        _fail(f"unknown source: {source_id}")
    return sources[source_id]


def _free_gb(path: Path) -> float:
    probe = path.resolve()
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / 1024**3


def _guard_disk(settings: Settings) -> None:
    free = _free_gb(settings.snapshot_dir)
    if free < settings.min_free_gb:
        _fail(f"disk space low: {free:.1f} GB free, need {settings.min_free_gb:.1f} GB", EXIT_DISK)


def _parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        _fail(f"invalid --since value: {value!r} (use an ISO date like 2026-11-01)")
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _refuse_unusable(src: SourceConfig) -> None:
    if src.consent in (ConsentStatus.BLOCKED, ConsentStatus.EXCLUDED):
        _fail(f"source {src.id} is {src.consent.value}: nothing may be fetched")


async def _run(src: SourceConfig, mode: Mode, max_items: int | None) -> dict:
    settings = Settings.from_env()
    configure_logging(settings.snapshot_dir.parent / "logs" / "engine.jsonl")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    async with open_engine(settings) as engine:
        if src.network == "vpn" and not await vpn_ready(engine.proxy_client, src.vpn_exit):
            return {
                "source_id": src.id,
                "stopped_reason": "vpn_down",
                "stopped": "vpn_down",
                "requests": 0,
            }
        summary = await engine.runner_for(src).run(src, mode=mode, max_items=max_items, stop=stop)
    return dataclasses.asdict(summary)


def _execute(source_id: str, mode: Mode, max_items: int | None) -> None:
    settings = _settings()
    src = _source(settings, source_id)
    _refuse_unusable(src)
    if mode is Mode.PROBE and src.consent is ConsentStatus.APPROVED:
        _fail(f"source {src.id} is approved: use `run {src.id} --max-items N` instead of probe")
    if mode is Mode.FULL and src.consent is not ConsentStatus.APPROVED:
        _fail(f"source {src.id} is {src.consent.value}: full runs need approval; use `probe`")
    _guard_disk(settings)
    try:
        report = asyncio.run(_run(src, mode, max_items))
    except RunRefused as exc:
        _fail(str(exc))
    typer.echo(json.dumps(report))


@app.command("migrate")
def migrate_cmd() -> None:
    """Apply database migrations."""
    settings = _settings()

    async def go() -> list[str]:
        pool = await create_pool(settings.database_url, schema=settings.db_schema)
        try:
            return await migrate(pool)
        finally:
            await pool.close()

    applied = asyncio.run(go())
    typer.echo(f"applied: {', '.join(applied) if applied else 'nothing'}")


@app.command("probe")
def probe_cmd(
    source: str, max: int | None = typer.Option(None, help="URLs to probe (max 4)")
) -> None:
    """Fetch a handful of URLs from a source that has no consent yet. Evidence only."""
    _execute(source, Mode.PROBE, max)


@app.command("run")
def run_cmd(source: str, max_items: int | None = typer.Option(None)) -> None:
    """Crawl an approved source."""
    _execute(source, Mode.FULL, max_items)


async def _status_lines(
    engine: Engine, sources: dict[str, SourceConfig], only: str | None
) -> list[str]:
    lines = []
    for src in sources.values():
        if only and src.id != only:
            continue
        async with engine.pool.connection() as conn:
            blocked = await (
                await conn.execute(
                    "SELECT blocked_reason FROM source_state WHERE source_id = %s AND blocked_at IS NOT NULL",
                    (src.id,),
                )
            ).fetchone()
            last = await (
                await conn.execute(
                    "SELECT mode, stopped_reason, started_at FROM run WHERE source_id = %s "
                    "ORDER BY started_at DESC LIMIT 1",
                    (src.id,),
                )
            ).fetchone()
            usage = await (
                await conn.execute(
                    "SELECT probe_count, fetch_count FROM gate_usage WHERE source_id = %s AND day = %s",
                    (src.id, datetime.now(UTC).date()),
                )
            ).fetchone()
        counts = await engine.frontier.counts(src.id)
        states = [f"{host}:{await engine.breaker.state(host)}" for host in src.hosts]
        breaker = ",".join(states)
        flag = f"YES ({blocked[0]})" if blocked else "no"
        used = f"probe={usage[0]} fetch={usage[1]}" if usage else "probe=0 fetch=0"
        last_run = f"{last[0]}/{last[1]} at {last[2]:%Y-%m-%d %H:%M}" if last else "none"
        open_quarantine = await engine.quarantine.count_open(src.id)
        async with engine.pool.connection() as conn:
            drift_row = await (
                await conn.execute(
                    "SELECT drift_warnings FROM run WHERE source_id = %s ORDER BY started_at DESC LIMIT 1",
                    (src.id,),
                )
            ).fetchone()
        drift = drift_row[0] if drift_row else 0
        queue = " ".join(f"{k}={v}" for k, v in counts.items() if v) or "empty"
        lines.append(
            f"{src.id}  tier={src.tier} consent={src.consent.value} blocked={flag} breaker={breaker} "
            f"queue[{queue}] today[{used}] last_run={last_run} quarantine={open_quarantine} drift={drift}"
        )
    return lines


@app.command("status")
def status_cmd(source: str | None = typer.Option(None)) -> None:
    """Show consent, blocks, breaker, queue and last run for every source."""
    settings = _settings()
    sources = load_sources(settings.sources_dir)
    if source and source not in sources:
        _fail(f"unknown source: {source}")

    async def go() -> list[str]:
        async with open_engine(settings) as engine:
            return await _status_lines(engine, sources, source)

    for line in asyncio.run(go()):
        typer.echo(line)
    typer.echo(
        f"free disk: {_free_gb(settings.snapshot_dir):.1f} GB (minimum {settings.min_free_gb:.1f})"
    )


@app.command("robots-check")
def robots_check_cmd(source: str) -> None:
    """Fetch only robots.txt for a source's hosts and print the verdict for its seeds."""
    settings = _settings()
    src = _source(settings, source)
    _refuse_unusable(src)

    async def go() -> list[str]:
        out = []
        async with open_engine(settings) as engine:
            for url in (*src.seeds, *(f"https://{h}/" for h in src.hosts)):
                v = await engine.robots.can_fetch(url)
                verdict = "allowed" if v.allowed else "DENIED"
                out.append(f"{verdict}  {url}  {v.reason}  crawl_delay={v.crawl_delay}")
        return out

    for line in asyncio.run(go()):
        typer.echo(line)


@source_app.command("clear")
def source_clear_cmd(
    source: str,
    reason: str = typer.Option(..., help="Why the block may be lifted (permission, fixed, ...)"),
    by: str = typer.Option(..., help="Who is clearing it"),
) -> None:
    """Lift a persistent block. Only a human should do this."""
    settings = _settings()
    _source(settings, source)

    async def go() -> None:
        async with open_engine(settings) as engine:
            await engine.gate.clear_block(source, by=by, reason=reason)

    asyncio.run(go())
    typer.echo(f"cleared block on {source}")


@app.command("reparse")
def reparse_cmd(source: str, since: str | None = typer.Option(None, help="ISO date")) -> None:
    """Re-run the adapter over stored snapshots."""
    settings = _settings()
    src = _source(settings, source)
    _refuse_unusable(src)
    cutoff = _parse_since(since)

    async def go() -> int:
        async with open_engine(settings) as engine:
            return await reparse(
                engine.pool, engine.snapshots, engine.records, ADAPTERS[src.adapter], src, cutoff
            )

    typer.echo(f"new records: {asyncio.run(go())}")


@quarantine_app.command("list")
def quarantine_list_cmd(source: str | None = typer.Option(None)) -> None:
    """Show open quarantine rows grouped by source, stage and error code."""
    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            return await engine.quarantine.summary(source)

    rows = asyncio.run(go())
    for source_id, stage, code, count in rows:
        typer.echo(f"{source_id}  {stage}  {code}  {count}")
    if not rows:
        typer.echo("no open quarantine")


@quarantine_app.command("replay")
def quarantine_replay_cmd(
    source: str,
    include_drift: Annotated[
        bool, typer.Option(help="Also replay drift-withheld rows (only after fixing the selectors)")
    ] = False,
) -> None:
    """Re-run the current parser over quarantined snapshots (drift is not judged again)."""
    settings = _settings()
    src = _source(settings, source)
    _refuse_unusable(src)

    async def go():
        async with open_engine(settings) as engine:
            return await replay_quarantine(
                engine.pool,
                engine.snapshots,
                engine.records,
                engine.quarantine,
                engine.projector,
                ADAPTERS[src.adapter],
                src,
            )

    summary = asyncio.run(go())
    typer.echo(json.dumps(dataclasses.asdict(summary)))


@app.command("project")
def project_cmd(source: str, since: str | None = typer.Option(None, help="ISO date")) -> None:
    """Backfill typed rows (listing_observation) from stored records. Idempotent."""
    settings = _settings()
    src = _source(settings, source)
    _refuse_unusable(src)
    cutoff = _parse_since(since)

    async def go():
        async with open_engine(settings) as engine:
            return await engine.projector.project_all(src, cutoff)

    summary = asyncio.run(go())
    typer.echo(
        json.dumps(
            {
                "cards": summary.cards,
                "projected": summary.projected,
                "unusable": summary.unusable,
                "review": summary.review,
            }
        )
    )


@app.command("prune")
def prune_cmd(days: Annotated[int, typer.Option(help="Keep this many days")] = 90) -> None:
    """Delete old request-log rows. Snapshots and records are never pruned."""
    settings = _settings()

    async def go() -> int:
        async with open_engine(settings) as engine:
            return await prune_request_log(engine.pool, days=days, now=datetime.now(UTC))

    typer.echo(f"deleted {asyncio.run(go())} request_log rows older than {days} days")


@app.command("export")
def export_cmd(
    out: Annotated[Path, typer.Option(help="Directory for the bundle")] = DEFAULT_BUNDLE_DIR,
    since: Annotated[str | None, typer.Option(help="ISO date: only newer rows")] = None,
) -> None:
    """Write a verified bundle of approved-source data for the VPS."""
    settings = _settings()
    cutoff = _parse_since(since)
    approved = {
        s.id
        for s in load_sources(settings.sources_dir).values()
        if s.consent is ConsentStatus.APPROVED
    }

    async def go():
        async with open_engine(settings) as engine:
            return await export_bundle(
                engine.pool,
                settings.snapshot_dir,
                out,
                approved_sources=approved,
                since=cutoff,
                now=datetime.now(UTC),
            )

    manifest = asyncio.run(go())
    problems = verify_bundle(out / manifest.name)
    typer.echo(json.dumps({"name": manifest.name, "counts": manifest.counts, "problems": problems}))
    if problems:
        raise typer.Exit(4)


@app.command("project-gujrera")
def project_gujrera_cmd(
    search_csv: Annotated[
        Path | None, typer.Option(help="GujRERA search CSV for reg_no and PIN")
    ] = None,
) -> None:
    """Fill the typed project table from stored GujRERA snapshots. Idempotent."""
    settings = _settings()
    root = Path(__file__).resolve().parents[2]
    ctx = ProjectContext(
        geo=load_geo(sorted((root / "config" / "geo").glob("*.yaml"))),
        project_type=load_vocab(root / "config" / "vocab" / "gujrera.yaml", "project_type"),
        status=load_vocab(root / "config" / "vocab" / "gujrera.yaml", "status"),
        today=datetime.now(UTC).date(),
    )
    search = load_search_csv(search_csv) if search_csv else {}

    async def go():
        async with open_engine(settings) as engine:
            return await project_gujrera(engine.pool, settings.snapshot_dir, ctx, search)

    typer.echo(json.dumps(asyncio.run(go()), indent=1))


@app.command("jantri-catalogue")
def jantri_catalogue_cmd(
    district: Annotated[str, typer.Option(help="District code, for example 12 for Ahmedabad")],
    max_requests: Annotated[int, typer.Option(help="Hard request budget")] = 120,
) -> None:
    """List talukas and villages of one Jantri district (3 s pacing), recording progress."""
    import httpx

    from atlas_engine.jantri import ChallengeDetected, JantriClient, catalogue_district

    settings = _settings()

    async def go():
        async with open_engine(settings) as engine, httpx.AsyncClient(timeout=30) as http:
            client = JantriClient(
                http, settings.user_agent, max_requests=max_requests, sleep=asyncio.sleep
            )
            try:
                return await catalogue_district(engine.pool, client, district, district)
            except ChallengeDetected as exc:
                typer.echo(f"STOPPED: {exc}; nothing was bypassed")
                raise typer.Exit(5) from exc

    typer.echo(json.dumps(asyncio.run(go())))


@app.command("jantri-rates")
def jantri_rates_cmd(
    district: Annotated[
        str,
        typer.Option(help="District code, or 'auto' for the next district with pending villages"),
    ],
    max_requests: Annotated[
        int, typer.Option(help="Cap for this run; the daily budget caps it further")
    ] = 3000,
    mode: Annotated[
        str,
        typer.Option(
            help="quick (residential land and flat, first survey), standard (core land types) or deep (all, three surveys)"
        ),
    ] = "quick",
) -> None:
    """Collect Jantri rates for pending villages (3 s pacing, resumable, shared daily budget, stops on challenge)."""
    import httpx

    from atlas_engine.jantri import (
        JantriClient,
        add_usage,
        budget_left,
        collect_rates,
        next_district,
    )
    from atlas_engine.jantri_policy import daily_cap, load_history, record_day
    from atlas_engine.jantri_rank import refresh_scores

    BATCH_VILLAGES = (
        40  # villages per district visit in auto mode, then the best district is picked again
    )

    settings = _settings()

    async def go():
        today = datetime.now(UTC).date()
        async with open_engine(settings) as engine, httpx.AsyncClient(timeout=40) as http:
            await refresh_scores(
                engine.pool
            )  # most valuable villages first (GujRERA addresses mention them)
            cap = daily_cap(
                await load_history(engine.pool, today), today
            )  # staged: promoted after clean days
            allowed = min(max_requests, await budget_left(engine.pool, today, cap))
            if allowed <= 0:
                return {"stopped": "budget", "requests": 0, "cap": cap}
            client = JantriClient(
                http, settings.user_agent, max_requests=allowed, sleep=asyncio.sleep
            )

            async def flush(
                count: int,
            ) -> None:  # usage is written after every village, so a crash cannot undercount
                await add_usage(engine.pool, today, count)

            total: dict = {"villages_done": 0, "villages_blocked": 0, "stopped": None, "cap": cap}
            flushed = (
                0  # cumulative on client.requests across every district visited this run (ERR-025)
            )
            try:
                while total["stopped"] is None:
                    code = await next_district(engine.pool) if district == "auto" else district
                    if code is None:
                        total["note"] = "nothing pending"
                        break
                    batch = await collect_rates(
                        engine.pool,
                        client,
                        code,
                        mode,
                        flush=flush,
                        limit=BATCH_VILLAGES if district == "auto" else None,
                        flushed=flushed,
                    )
                    flushed = batch["flushed"]
                    for key in ("villages_done", "villages_blocked"):
                        total[key] += batch[key]
                    total["stopped"], total["district"] = batch["stopped"], code
                    if district != "auto" or batch["villages_attempted"] == 0:
                        break
            finally:
                await record_day(
                    engine.pool, today, requests=client.requests, errors=client.errors,
                    escalations=client.escalations, degraded=total["stopped"] == "degraded",
                    challenge=total["stopped"] == "challenge",
                )  # fmt: skip
            return {**total, "requests": client.requests}

    summary = asyncio.run(go())
    typer.echo(json.dumps(summary))
    if summary.get("stopped") == "challenge":
        raise typer.Exit(5)


@app.command("fetch-doc")
def fetch_doc_cmd(
    urls: Annotated[list[str], typer.Argument(help="One or more file or page URLs")],
    source: Annotated[str, typer.Option(help="Source label the files are filed under")],
    pace: Annotated[float, typer.Option(help="Seconds between requests")] = 5.0,
    max_mb: Annotated[int, typer.Option(help="Largest file accepted, in MB")] = 200,
) -> None:
    """Download reference files (PDF, XLSX, ZIP, pages) once each: government hosts direct, others through the VPN; blocks are refused."""
    import httpx

    from atlas_engine.documents import DocumentRefused, fetch_document, route_for
    from atlas_engine.vpn import vpn_ready

    settings = _settings()

    async def go() -> list[dict]:
        out: list[dict] = []
        async with open_engine(settings) as engine:
            direct = httpx.AsyncClient(timeout=120, headers={"User-Agent": settings.user_agent})
            try:
                for index, url in enumerate(urls):
                    if index:
                        await asyncio.sleep(pace)
                    route = route_for(url)
                    client = direct if route == "direct" else engine.proxy_client
                    if client is None or (
                        route == "vpn" and not await vpn_ready(engine.proxy_client)
                    ):
                        out.append({"url": url, "refused": "vpn_unavailable"})
                        continue
                    try:
                        doc = await fetch_document(
                            engine.pool,
                            client,
                            url,
                            source=source,
                            directory=settings.root / "engine" / "documents",
                            route=route,
                            max_bytes=max_mb * 1024 * 1024,
                        )
                        out.append(
                            {
                                "url": url,
                                "route": route,
                                "bytes": doc.bytes,
                                "sha256": doc.sha256,
                                "path": doc.path,
                                "type": doc.content_type[:40],
                            }
                        )
                    except (DocumentRefused, httpx.HTTPError) as exc:
                        out.append(
                            {
                                "url": url,
                                "route": route,
                                "refused": f"{type(exc).__name__}: {str(exc)[:100]}",
                            }
                        )
            finally:
                await direct.aclose()
        return out

    for row in asyncio.run(go()):
        typer.echo(json.dumps(row))


@app.command("export-jantri")
def export_jantri_cmd(
    day: Annotated[str, typer.Option("--date", help="UTC date YYYY-MM-DD")],
    out: Annotated[Path, typer.Option(help="CSV file to write")],
) -> None:
    """Write the day's Jantri rates with names, per-value statuses, page hash and the inferred unit."""
    from atlas_engine.jantri_export import export_rates_csv

    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            return await export_rates_csv(engine.pool, date.fromisoformat(day), out)

    typer.echo(json.dumps({"date": day, "rows": asyncio.run(go()), "file": str(out)}))


@app.command("supervise")
def supervise_cmd(
    jobs_file: Annotated[
        Path | None, typer.Option(help="Job definitions (default config/supervisor/jobs.yaml)")
    ] = None,
    print_launchd: Annotated[
        bool, typer.Option(help="Print the launchd definition and exit")
    ] = False,
) -> None:
    """Keep every background job alive under the restart policy; stall detection, alerts, status and heartbeat."""
    import os
    import signal
    import subprocess
    import sys

    from atlas_engine.supervisor.alerts import Alerter
    from atlas_engine.supervisor.email_sink import SmtpNotifier
    from atlas_engine.supervisor.health import acquire_lock, launchd_plist
    from atlas_engine.supervisor.jobs import load_jobs
    from atlas_engine.supervisor.runner import Supervisor
    from atlas_engine.supervisor.sql_probe import SqlProbe

    root = Path(__file__).resolve().parents[2]
    if print_launchd:
        typer.echo(launchd_plist(str(root), sys.executable))
        return
    status_dir = root / "status"
    status_dir.mkdir(exist_ok=True)
    if not acquire_lock(status_dir / "supervisor.lock", pid=os.getpid()):
        _fail("another supervisor is already running", 1)
    specs = load_jobs(jobs_file or root / "config" / "supervisor" / "jobs.yaml")
    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            probe = SqlProbe(engine.pool)
            sup = Supervisor(
                specs, probe=probe, stop_probe=probe.stop,
                alerter=Alerter(status_dir, critical_sinks=[sink] if (sink := SmtpNotifier.from_env(os.environ)) else []),
                log_dir=status_dir / "logs", cwd=root,
            )  # fmt: skip
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, sup.stop)
            await sup.run()

    # keep the Mac awake for as long as this process lives
    subprocess.Popen(["caffeinate", "-i", "-s", "-w", str(os.getpid())])
    asyncio.run(go())


@app.command("health")
def health_cmd(
    clear: Annotated[str | None, typer.Option(help="Unblock a job that waits for a person")] = None,
) -> None:
    """Show supervisor and job health; exit code 1 when anything needs attention."""
    import time

    from atlas_engine.supervisor.health import evaluate

    status_dir = Path(__file__).resolve().parents[2] / "status"
    if clear:
        marker = status_dir / "blocked" / clear
        typer.echo(f"cleared {clear}" if marker.exists() else f"{clear} is not blocked")
        marker.unlink(missing_ok=True)
        return
    path = status_dir / "status.json"
    data = json.loads(path.read_text()) if path.exists() else None
    report = evaluate(data, now=time.time())
    for name, job in sorted((data or {}).get("jobs", {}).items()):
        typer.echo(
            f"{name:26} {job.get('state', '?'):13} restarts={job.get('restarts', 0)} last_exit={job.get('last_exit')} "
            f"stop={job.get('last_stop')} progress={job.get('progress')}"
        )
    typer.echo("HEALTHY" if report.ok else "ATTENTION:\n  " + "\n  ".join(report.problems))
    if not report.ok:
        raise typer.Exit(1)


@app.command("jantri-status")
def jantri_status_cmd(
    find: Annotated[
        list[str] | None, typer.Option(help="Village name fragments to look up")
    ] = None,
) -> None:
    """Show what the Jantri tracker has listed and what is pending; optionally find villages by name."""
    from atlas_engine.jantri import status_counts

    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            counts = await status_counts(engine.pool)
            found = []
            async with engine.pool.connection() as conn:
                for fragment in find or []:
                    cur = await conn.execute(
                        "SELECT node_id, name FROM jantri_node WHERE level = 'village' AND upper(name) LIKE %s "
                        "ORDER BY node_id LIMIT 20",
                        (f"%{fragment.upper()}%",),
                    )
                    found.append((fragment, [(r[0], r[1]) for r in await cur.fetchall()]))
            return counts, found

    counts, found = asyncio.run(go())
    for level, status, n in counts:
        typer.echo(f"{level:9} {status:8} {n}")
    for fragment, rows in found:
        typer.echo(f"{fragment}: {rows}")


@app.command("intake-file")
def intake_file_cmd(
    path: Annotated[
        Path, typer.Argument(help="Third-party file: CSV, JSON, XLSX or a zip of those")
    ],
    out: Annotated[
        Path, typer.Option(help="Folder for the cleaned file, rates, report and producer report")
    ],
    as_of: Annotated[str, typer.Option(help="File arrival date YYYY-MM-DD")],
    profile: Annotated[
        str | None,
        typer.Option(
            help="Producer profile name in config/intake (enables gates and the baseline)"
        ),
    ] = None,
) -> None:
    """Clean a third-party file of any format with gates, anomaly grouping and a producer report."""
    from atlas_engine.intake_process import process_file

    root = Path(__file__).resolve().parents[2]
    settings = _settings() if profile else None

    async def go():
        if settings is None:
            return await process_file(path, out, as_of=as_of, producer=None, root=root)
        async with open_engine(settings) as engine:
            return await process_file(
                path, out, as_of=as_of, producer=profile, root=root, pool=engine.pool
            )

    summary = asyncio.run(go())
    typer.echo(json.dumps(summary, indent=1))
    if summary["held"]:
        raise typer.Exit(6)


@app.command("intake-inbox")
def intake_inbox_cmd(
    inbox: Annotated[Path, typer.Option(help="Folder with one sub-folder per producer")] = Path(
        "inbox"
    ),
) -> None:
    """Process every new file in the inbox once: processed/ or held/ with cleaned output, report and producer report."""
    from atlas_engine.intake_process import run_inbox

    root = Path(__file__).resolve().parents[2]
    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            return await run_inbox(inbox, root=root, pool=engine.pool)

    summaries = asyncio.run(go())
    for item in summaries:
        typer.echo(
            json.dumps({k: item[k] for k in ("file", "held", "rows", "usable", "hold_reasons")})
        )
    typer.echo(
        json.dumps({"processed": len(summaries), "held": sum(1 for s in summaries if s["held"])})
    )


@app.command("export-gujrera")
def export_gujrera_cmd(
    day: Annotated[str, typer.Option("--date", help="UTC date YYYY-MM-DD")],
    out: Annotated[Path, typer.Option(help="CSV file to write")],
) -> None:
    """Write the day's non-personal GujRERA CSV (projects and inventory rows)."""
    settings = _settings()

    async def go():
        async with open_engine(settings) as engine:
            docs, skipped = await load_day(
                engine.pool, settings.snapshot_dir, date.fromisoformat(day)
            )
        return len(docs), skipped, write_daily_csv(docs, out)

    projects, skipped, rows = asyncio.run(go())
    typer.echo(
        json.dumps(
            {"date": day, "projects": projects, "skipped": skipped, "rows": rows, "file": str(out)}
        )
    )


if __name__ == "__main__":
    app()
