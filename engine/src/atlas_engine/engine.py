"""Wires the components together for one process."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx
from psycopg_pool import AsyncConnectionPool

from atlas_engine.adapters.registry import ADAPTERS
from atlas_engine.breaker import Breaker
from atlas_engine.browser import BrowserTransport
from atlas_engine.config import Settings, SourceConfig
from atlas_engine.db import create_pool
from atlas_engine.fetcher import Fetcher
from atlas_engine.formats.drift import DriftMonitor
from atlas_engine.formats.projector import Projector
from atlas_engine.frontier import Frontier
from atlas_engine.gate import AccessGate
from atlas_engine.quarantine import Quarantine
from atlas_engine.ratelimit import HostLimiter
from atlas_engine.records import RecordStore
from atlas_engine.robots import RobotsCache
from atlas_engine.runner import Runner
from atlas_engine.snapshots import SnapshotStore

TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)


@dataclass
class Engine:
    settings: Settings
    pool: AsyncConnectionPool
    client: httpx.AsyncClient
    gate: AccessGate
    robots: RobotsCache
    breaker: Breaker
    frontier: Frontier
    snapshots: SnapshotStore
    records: RecordStore
    quarantine: Quarantine
    projector: Projector
    drift: DriftMonitor
    proxy_client: httpx.AsyncClient | None = None
    proxy_robots: RobotsCache | None = None
    browser_clients: list = field(default_factory=list)

    def runner_for(self, src: SourceConfig) -> Runner:
        browser_client = None
        if src.render == "browser":
            browser_client = httpx.AsyncClient(
                transport=BrowserTransport(
                    user_agent=self.settings.user_agent,
                    proxy=self.settings.vpn_proxy_url if src.network == "vpn" else None,
                    allowed_hosts=src.hosts,
                ),
                timeout=httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0),
            )
            self.browser_clients.append(browser_client)
        limiter = HostLimiter(min_interval=src.rate_seconds, concurrency=src.concurrency)
        fetcher = Fetcher(
            gate=self.gate,
            robots=self.robots,
            breaker=self.breaker,
            limiter=limiter,
            snapshots=self.snapshots,
            client=self.client,
            user_agent=self.settings.user_agent,
            proxy_client=self.proxy_client,
            proxy_robots=self.proxy_robots,
            browser_client=browser_client,
        )
        return Runner(
            pool=self.pool,
            fetcher=fetcher,
            frontier=self.frontier,
            snapshots=self.snapshots,
            records=self.records,
            quarantine=self.quarantine,
            projector=self.projector,
            drift=self.drift,
            adapters=ADAPTERS,
            lease_seconds=self.settings.lease_seconds,
            full_sweep=self.settings.full_sweep,
        )


@asynccontextmanager
async def open_engine(settings: Settings) -> AsyncIterator[Engine]:
    pool = await create_pool(settings.database_url, schema=settings.db_schema)
    client = httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": settings.user_agent})
    quarantine = Quarantine(pool)
    proxy_client = (
        httpx.AsyncClient(
            timeout=TIMEOUT,
            headers={"User-Agent": settings.user_agent},
            proxy=settings.vpn_proxy_url,
        )
        if settings.vpn_proxy_url
        else None
    )
    engine = Engine(
        settings=settings,
        pool=pool,
        client=client,
        gate=AccessGate(pool, root=settings.root),
        robots=RobotsCache(pool, client, user_agent=settings.user_agent),
        breaker=Breaker(pool),
        frontier=Frontier(pool),
        snapshots=SnapshotStore(pool, settings.snapshot_dir),
        records=RecordStore(pool),
        quarantine=quarantine,
        projector=Projector(pool, quarantine, gazetteer_dir=settings.gazetteer_dir),
        drift=DriftMonitor(pool),
        proxy_client=proxy_client,
        proxy_robots=(
            RobotsCache(pool, proxy_client, user_agent=settings.user_agent)
            if proxy_client
            else None
        ),
    )
    try:
        yield engine
    finally:
        await client.aclose()
        if proxy_client:
            await proxy_client.aclose()
        for opened in engine.browser_clients:
            await opened.aclose()
        await pool.close()
