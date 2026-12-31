import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from atlas_engine.config import ConsentStatus, SourceConfig
from atlas_engine.gate import AccessGate, Mode, load_decision


def make_source(**overrides) -> SourceConfig:
    base = {
        "id": "src",
        "tier": "A",
        "consent": ConsentStatus.PENDING,
        "hosts": ("example.com",),
        "adapter": "sitemap",
    }
    return SourceConfig(**{**base, **overrides})


class Clock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(datetime(2026, 11, 20, 12, 0, tzinfo=UTC))


def write_decision(root: Path, name: str, expires: str) -> str:
    path = root / "docs" / "access_decisions" / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        f"source: {name}\napproved_on: 2026-11-01\nexpires: {expires}\n"
        "rate_seconds: 3\ncontacts: drop\napprover: Nash\nevidence: email 2026-11-01\n"
        "---\nPermission notes.\n"
    )
    return f"docs/access_decisions/{name}.md"


@pytest.fixture
def gate(db, tmp_path, clock) -> AccessGate:
    return AccessGate(db, root=tmp_path, clock=clock)


async def test_approved_with_valid_decision_allows_full(gate, tmp_path):
    rel = write_decision(tmp_path, "src", "2027-01-01")
    decision = await gate.reserve(make_source(consent=ConsentStatus.APPROVED, decision_file=rel))
    assert decision.allowed and decision.mode is Mode.FULL


async def test_approved_with_expired_decision_is_denied(gate, tmp_path):
    rel = write_decision(tmp_path, "src", "2026-11-19")
    decision = await gate.reserve(make_source(consent=ConsentStatus.APPROVED, decision_file=rel))
    assert not decision.allowed and "expired" in decision.reason


async def test_approved_with_missing_decision_file_is_denied(gate):
    src = make_source(consent=ConsentStatus.APPROVED, decision_file="docs/none.md")
    decision = await gate.reserve(src)
    assert not decision.allowed and "decision" in decision.reason


async def test_pending_allows_probe_up_to_four_per_day(gate):
    src = make_source()
    results = [await gate.reserve(src) for _ in range(5)]
    assert [r.allowed for r in results] == [True, True, True, True, False]
    assert all(r.mode is Mode.PROBE for r in results[:4])
    assert "probe" in results[4].reason


async def test_probe_max_is_respected_and_zero_means_none(gate):
    assert (await gate.reserve(make_source(id="two", probe_max=2))).allowed
    assert (await gate.reserve(make_source(id="two", probe_max=2))).allowed
    assert not (await gate.reserve(make_source(id="two", probe_max=2))).allowed
    assert not (await gate.reserve(make_source(id="zero", probe_max=0))).allowed


@pytest.mark.parametrize("consent", [ConsentStatus.BLOCKED, ConsentStatus.EXCLUDED])
async def test_blocked_and_excluded_never_allowed(gate, consent):
    decision = await gate.reserve(make_source(consent=consent))
    assert not decision.allowed


async def test_daily_budget_exhausts_and_resets_next_utc_day(gate, tmp_path, clock):
    rel = write_decision(tmp_path, "src", "2027-01-01")
    src = make_source(consent=ConsentStatus.APPROVED, decision_file=rel, daily_budget=2)
    assert (await gate.reserve(src)).allowed
    assert (await gate.reserve(src)).allowed
    third = await gate.reserve(src)
    assert not third.allowed and "budget" in third.reason
    clock.now += timedelta(days=1)
    assert (await gate.reserve(src)).allowed


async def test_concurrent_reservations_cannot_exceed_probe_limit(db, tmp_path, clock):
    gates = [AccessGate(db, root=tmp_path, clock=clock) for _ in range(10)]
    src = make_source()
    results = await asyncio.gather(*(g.reserve(src) for g in gates))
    assert sum(r.allowed for r in results) == 4


async def test_block_persists_across_days_until_a_human_clears_it(gate, tmp_path, clock):
    rel = write_decision(tmp_path, "src", "2027-01-01")
    approved = make_source(consent=ConsentStatus.APPROVED, decision_file=rel)
    pending = make_source(id="p")
    await gate.mark_blocked("src", "403 challenge page")
    await gate.mark_blocked("p", "403 challenge page")
    clock.now += timedelta(days=3)
    for src in (approved, pending):
        decision = await gate.reserve(src)
        assert not decision.allowed and "blocked" in decision.reason
    await gate.clear_block("p", by="nash", reason="permission granted")
    assert (await gate.reserve(pending)).allowed


def test_load_decision_parses_front_matter(tmp_path):
    rel = write_decision(tmp_path, "src", "2027-01-01")
    decision = load_decision(tmp_path / rel)
    assert decision.source == "src"
    assert decision.expires.isoformat() == "2027-01-01"
    assert decision.contacts == "drop"


def test_load_decision_rejects_missing_fields(tmp_path):
    path = tmp_path / "bad.md"
    path.write_text("---\nsource: x\n---\n")
    with pytest.raises(ValueError):
        load_decision(path)


def decision_text(**kw) -> str:
    fields = {
        "source": "src",
        "approved_on": "2026-11-01",
        "expires": "2027-01-01",
        "rate_seconds": "3",
        "contacts": "drop",
        "approver": "Nash",
        "evidence": "email",
    }
    fields.update(kw)
    return "---\n" + "".join(f"{k}: {v}\n" for k, v in fields.items()) + "---\n"


async def put_decision(tmp_path, **kw) -> str:
    path = tmp_path / "docs" / "access_decisions" / "src.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(decision_text(**kw))
    return "docs/access_decisions/src.md"


async def test_decision_written_for_another_source_is_rejected(gate, tmp_path):
    rel = await put_decision(tmp_path, source="baanknet")
    decision = await gate.reserve(make_source(consent=ConsentStatus.APPROVED, decision_file=rel))
    assert not decision.allowed and "another source" in decision.reason


async def test_yaml_rate_faster_than_the_decision_allows_is_rejected(gate, tmp_path):
    rel = await put_decision(tmp_path, rate_seconds="3")
    src = make_source(consent=ConsentStatus.APPROVED, decision_file=rel, rate_seconds=2.0)
    decision = await gate.reserve(src)
    assert not decision.allowed and "rate" in decision.reason


async def test_contacts_policy_must_match_the_decision(gate, tmp_path):
    rel = await put_decision(tmp_path, contacts="drop")
    src = make_source(consent=ConsentStatus.APPROVED, decision_file=rel, contacts="vault")
    decision = await gate.reserve(src)
    assert not decision.allowed and "contacts" in decision.reason


async def test_decision_approved_in_the_future_is_rejected(gate, tmp_path):
    rel = await put_decision(tmp_path, approved_on="2026-12-25")
    decision = await gate.reserve(make_source(consent=ConsentStatus.APPROVED, decision_file=rel))
    assert not decision.allowed and "future" in decision.reason


async def test_decision_path_cannot_escape_the_root(gate, tmp_path):
    outside = tmp_path.parent / "outside.md"
    outside.write_text(decision_text())
    src = make_source(consent=ConsentStatus.APPROVED, decision_file="../outside.md")
    decision = await gate.reserve(src)
    assert not decision.allowed and "outside" in decision.reason
