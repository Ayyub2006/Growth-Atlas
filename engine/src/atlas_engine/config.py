"""Source registry: one YAML file per source, validated at load time."""

from __future__ import annotations

import os
import re
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

MIN_RATE_SECONDS = 3.0
CANONICAL_FIELDS = ("title", "price", "area", "bhk", "locality", "listed", "link")
ENGINE_DIR = Path(__file__).resolve().parents[2]
# One measure per source, never blended (docs/platform data contract).
MeasureType = Literal[
    "asking_price",
    "registered_txn_index",
    "lender_valuation_index",
    "statutory_rate",
    "supply",
    "rent",
    "context",
]
MEASURE_TYPES = MeasureType.__args__


class ConsentStatus(str, Enum):
    APPROVED = "approved"
    PENDING = "pending_consent"
    BLOCKED = "blocked"
    EXCLUDED = "excluded"


class SourceConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    tier: Literal["A", "B", "C"]
    consent: ConsentStatus
    hosts: tuple[str, ...]
    adapter: str
    seeds: tuple[str, ...] = ()
    rate_seconds: float = Field(default=3.0, gt=0)
    concurrency: int = Field(default=1, ge=1)
    daily_budget: int = Field(default=500, ge=1)
    probe_max: int = Field(default=4, ge=0, le=4)
    max_depth: int = Field(default=3, ge=0)
    contacts: Literal["drop", "vault"] = "drop"
    decision_file: str | None = None
    options: dict = Field(default_factory=dict)
    field_map: dict[str, str] = Field(default_factory=dict)
    price_unit_default: Literal["lakh", "crore", "thousand", "rupee"] | None = None
    bigha_sqft: Decimal | None = Field(default=None, gt=0)
    gazetteer: str | None = None
    measure_type: MeasureType | None = None
    render: Literal["http", "browser"] = (
        "http"  # browser: rendered in headless Chromium (JavaScript sites)
    )
    network: Literal["direct", "vpn"] = "direct"  # vpn: only through the proxy, never directly
    vpn_exit: Literal["us", "not_india"] = (
        "us"  # the exit country policy vpn_ready() enforces for this source when network == vpn
    )
    ignore_robots: bool = (
        False  # owner policy 2026-11-26: private in-house use; never bypasses bot protection
    )

    @model_validator(mode="after")
    def _enforce_policy(self) -> SourceConfig:
        if self.tier == "C" and self.consent is ConsentStatus.APPROVED:
            raise ValueError("tier C sources can never be approved")
        if self.rate_seconds < MIN_RATE_SECONDS and not self.decision_file:
            raise ValueError("rate_seconds below 3.0 requires a decision_file")
        if self.consent is ConsentStatus.APPROVED and not self.decision_file:
            raise ValueError("approved sources require a decision_file")
        unknown = set(self.field_map) - set(CANONICAL_FIELDS)
        if unknown:
            raise ValueError(f"field_map has unknown canonical fields: {sorted(unknown)}")
        if self.ignore_robots and not self.decision_file:
            raise ValueError("ignore_robots requires a decision_file")
        if self.contacts == "vault" and not self.decision_file:
            raise ValueError("contacts: vault requires a decision_file")
        return self


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    database_url: str
    snapshot_dir: Path
    contact_email: str
    db_schema: str | None = None
    sources_dir: Path = ENGINE_DIR / "config" / "sources"
    root: Path = ENGINE_DIR.parent
    min_free_gb: float = 5.0
    lease_seconds: float = 120.0
    gazetteer_dir: Path = ENGINE_DIR / "config" / "gazetteer"
    vpn_proxy_url: str | None = None
    full_sweep: bool = False

    @property
    def user_agent(self) -> str:
        return f"AtlasResearchBot/0.1 (+contact: {self.contact_email})"

    @classmethod
    def from_env(cls) -> Settings:
        for name in ("DATABASE_URL", "ATLAS_CONTACT_EMAIL"):
            if not os.environ.get(name):
                raise ValueError(f"{name} must be set")
        return cls(
            database_url=os.environ["DATABASE_URL"],
            snapshot_dir=Path(os.environ.get("ATLAS_SNAPSHOT_DIR", "./snapshots")),
            contact_email=os.environ["ATLAS_CONTACT_EMAIL"],
            db_schema=os.environ.get("ATLAS_DB_SCHEMA") or None,
            vpn_proxy_url=os.environ.get("ATLAS_VPN_PROXY_URL") or None,
            full_sweep=os.environ.get("ATLAS_FULL_SWEEP") == "1",
            sources_dir=Path(
                os.environ.get("ATLAS_SOURCES_DIR", ENGINE_DIR / "config" / "sources")
            ),
            root=Path(os.environ.get("ATLAS_ROOT", ENGINE_DIR.parent)),
            min_free_gb=float(os.environ.get("ATLAS_MIN_FREE_GB", "5")),
            lease_seconds=float(os.environ.get("ATLAS_LEASE_SECONDS", "120")),
            gazetteer_dir=Path(
                os.environ.get("ATLAS_GAZETTEER_DIR", ENGINE_DIR / "config" / "gazetteer")
            ),
        )


def load_sources(directory: Path) -> dict[str, SourceConfig]:
    sources: dict[str, SourceConfig] = {}
    for path in sorted(Path(directory).glob("*.yaml")):
        source = SourceConfig(**yaml.safe_load(path.read_text()))
        if source.id in sources:
            raise ValueError(f"duplicate source id: {source.id}")
        sources[source.id] = source
    return sources


MAX_DECODE_ROUNDS = 6


def _views(url: str) -> list[str]:
    """The URL as written and percent-decoded repeatedly until it stops changing, so encoding cannot hide a denied word."""
    views = [url]
    for _ in range(MAX_DECODE_ROUNDS):
        decoded = unquote(views[-1])
        if decoded == views[-1]:
            break
        views.append(decoded)
    return views


def url_in_scope(src: SourceConfig, url: str) -> bool:
    """In scope = matches `options.url_allow` (none: everything) and none of `options.url_deny`."""
    allow = src.options.get("url_allow") or []
    deny = src.options.get("url_deny") or []
    if any(re.search(pattern, view) for pattern in deny for view in _views(url)):
        return False
    target = url.split("#", 1)[0].split("?", 1)[
        0
    ]  # allow patterns never match inside a query string
    return not allow or any(re.search(pattern, target) for pattern in allow)
