"""Shared test wiring: real Postgres, real components, fake time."""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx

from atlas_engine.breaker import Breaker
from atlas_engine.config import ConsentStatus, SourceConfig
from atlas_engine.fetcher import Fetcher
from atlas_engine.formats.drift import DriftMonitor
from atlas_engine.formats.projector import Projector
from atlas_engine.frontier import Frontier
from atlas_engine.gate import AccessGate
from atlas_engine.quarantine import Quarantine
from atlas_engine.ratelimit import HostLimiter
from atlas_engine.records import RecordStore
from atlas_engine.robots import RobotsCache
from atlas_engine.snapshots import SnapshotStore

UA = "AtlasResearchBot/0.1 (+contact: test@example.com)"
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
DECISION = (
    "---\nsource: s\napproved_on: 2026-11-01\nexpires: 2027-12-31\nrate_seconds: 3\n"
    "contacts: drop\napprover: Nash\nevidence: test\n---\n"
)


class FakeTime:
    """Monotonic seconds; sleeping advances it instantly."""

    def __init__(self):
        self.t = 1000.0

    def clock(self):
        return self.t

    async def sleep(self, seconds):
        self.t += max(seconds, 0)


class WallClock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


def write_decision(root, source_id, *, rate=3.0, contacts="drop", approved_on="2026-11-01"):
    path = root / "docs" / "access_decisions" / f"{source_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nsource: {source_id}\napproved_on: {approved_on}\nexpires: 2099-12-31\n"
        f"rate_seconds: {rate}\ncontacts: {contacts}\napprover: Nash\nevidence: test\n---\n"
    )
    return f"docs/access_decisions/{source_id}.md"


def make_source(consent=ConsentStatus.APPROVED, **kw) -> SourceConfig:
    base = {
        "id": "s",
        "tier": "A",
        "consent": consent,
        "hosts": ("127.0.0.1",),
        "adapter": "sitemap",
        "decision_file": "docs/access_decisions/s.md"
        if consent is ConsentStatus.APPROVED
        else None,
    }
    return SourceConfig(**{**base, **kw})


def build_env(db, tmp_path, ft: FakeTime, wall: WallClock, limiter=None) -> SimpleNamespace:
    decision = tmp_path / "docs" / "access_decisions" / "s.md"
    decision.parent.mkdir(parents=True, exist_ok=True)
    decision.write_text(DECISION)
    client = httpx.AsyncClient(timeout=httpx.Timeout(0.5))
    limiter = limiter or HostLimiter(
        min_interval=3.0,
        concurrency=1,
        jitter=0.0,
        clock=ft.clock,
        sleeper=ft.sleep,
        rng=random.Random(1),
    )
    gate = AccessGate(db, root=tmp_path, clock=wall)
    robots = RobotsCache(db, client, user_agent=UA, clock=wall)
    breaker = Breaker(db, clock=wall)
    snapshots = SnapshotStore(db, tmp_path / "snapshots")
    fetcher = Fetcher(
        gate=gate,
        robots=robots,
        breaker=breaker,
        limiter=limiter,
        snapshots=snapshots,
        client=client,
        user_agent=UA,
        clock=wall,
        monotonic=ft.clock,
    )
    quarantine = Quarantine(db, clock=wall)
    projector = Projector(
        db,
        quarantine,
        gazetteer_dir=Path(__file__).resolve().parents[1] / "config" / "gazetteer",
        clock=wall,
    )
    return SimpleNamespace(
        db=db,
        gate=gate,
        robots=robots,
        breaker=breaker,
        limiter=limiter,
        snapshots=snapshots,
        client=client,
        fetcher=fetcher,
        frontier=Frontier(db, clock=wall),
        records=RecordStore(db),
        quarantine=quarantine,
        projector=projector,
        drift=DriftMonitor(db, clock=wall),
        ft=ft,
        wall=wall,
    )
