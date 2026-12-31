"""One intake run for any format: tables, roles (profile or signature), cleaned listings, dated published rates, report.

A table's role comes from the producer profile (config/intake/<producer>.yaml). Without a profile, roles are proposed
by column signature and the file is HELD, so nothing is guessed into the blend. Nothing is dropped silently:
every table and section appears in the report with its role.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from atlas_engine.formats.values.locality import Gazetteer
from atlas_engine.formats.values.periods import parse_period
from atlas_engine.intake import _decimal, _int_text, _safe_cell, clean_file
from atlas_engine.intake_gates import (
    Gates,
    build_anomalies,
    evaluate_gates,
    file_profile,
    producer_report,
)
from atlas_engine.intake_tables import LoadedTables, load_tables

LISTING_SIGNATURE = {"price_inr", "area_sqft", "locality"}
RATE_SIGNATURE = {"rate_inr_sqft", "period"}
IGNORED_ROLES = {"derived_ignore", "links_ignore", "context_ignore"}


@dataclass(frozen=True)
class TableRole:
    table: str
    role: str
    how: str  # profile | signature | none


@dataclass
class IntakeResult:
    listings: list[dict]
    published_rates: list[dict]
    report: dict


@dataclass(frozen=True)
class Producer:
    name: str
    roles: dict[str, str]
    gates: Gates


def load_producer(path: Path) -> Producer:
    doc = yaml.safe_load(Path(path).read_text())
    gates = doc.get("gates", {})
    return Producer(
        name=doc["producer"],
        roles=load_profile(path),
        gates=Gates(
            required_columns=tuple(gates.get("required_columns", ())),
            min_usable_rate=float(gates.get("min_usable_rate", 0.4)),
            max_row_swing=float(gates.get("max_row_swing", 0.5)),
            max_fill_drop=float(gates.get("max_fill_drop", 0.2)),
        ),
    )


def load_profile(path: Path) -> dict[str, str]:
    """Casefolded table name -> role."""
    doc = yaml.safe_load(Path(path).read_text())
    return {name.casefold(): rule["role"] for rule in doc["tables"] for name in rule["names"]}


def assign_roles(loaded: LoadedTables, profile: dict[str, str] | None) -> list[TableRole]:
    roles = []
    for table, rows in loaded.tables.items():
        columns = {c for row in rows[:20] for c in row}
        if profile and table.casefold() in profile:
            roles.append(TableRole(table, profile[table.casefold()], "profile"))
        elif LISTING_SIGNATURE <= columns:
            roles.append(TableRole(table, "listing", "signature"))
        elif RATE_SIGNATURE <= columns:
            roles.append(TableRole(table, "published_rate", "signature"))
        else:
            roles.append(TableRole(table, "unknown", "none"))
    for (
        section
    ) in loaded.skipped:  # sections without records: informational roles only, never data roles
        role = profile.get(section.casefold(), "unknown") if profile else "unknown"
        role = role if role in IGNORED_ROLES else "unknown"
        roles.append(TableRole(section, role, "profile" if role != "unknown" else "none"))
    return roles


def _rate_rows(table: str, rows: list[dict], as_of: str, sha: str, today: date) -> list[dict]:
    out = []
    for row in rows:
        period = parse_period(row.get("period"), today=today)
        rate = _decimal(row.get("rate_inr_sqft"))
        flags = [] if rate else ["rate:missing_or_invalid"]
        if not period.ok:
            flags.append("period:unparsed")
        out.append(
            {
                "source_table": _safe_cell(table), "city": _safe_cell(row.get("city", "")),
                "locality": _safe_cell(row.get("locality", "")), "data_type": _safe_cell(row.get("data_type", "")),
                "rate_inr_sqft": _int_text(rate), "change_pct_raw": _safe_cell(row.get("change_pct", "")),
                "period_raw": _safe_cell(row.get("period", "")), "period_label": period.label or "",
                "period_start": period.start.isoformat() if period.start else "",
                "period_end": period.end.isoformat() if period.end else "",
                "provisional": "true" if period.provisional else "false", "source_raw": _safe_cell(row.get("source", "")),
                "measure_type": "context", "as_of": as_of, "file_sha256": sha, "flags": "|".join(flags),
            }
        )  # fmt: skip
    return out


async def run_intake(
    body: bytes,
    name: str,
    *,
    as_of: str,
    profile: dict[str, str] | None,
    gazetteer: Gazetteer | None,
    gates: Gates | None = None,
    previous: dict | None = None,
) -> IntakeResult:
    try:
        return await _run_intake(body, name, as_of, profile, gazetteer, gates or Gates(), previous)
    except Exception as exc:  # noqa: BLE001 - any failure holds the file instead of stopping the daily run
        report = {
            "file_sha256": hashlib.sha256(body).hexdigest(),
            "format": "unknown",
            "as_of": as_of,
            "notes": [],
            "tables": [],
            "held": True,
            "hold_reasons": ["internal_error"],
            "error": type(exc).__name__,
        }
        return IntakeResult([], [], report)


async def _run_intake(
    body: bytes,
    name: str,
    as_of: str,
    profile: dict[str, str] | None,
    gazetteer: Gazetteer | None,
    gates: Gates,
    previous: dict | None,
) -> IntakeResult:
    sha = hashlib.sha256(body).hexdigest()
    loaded = await load_tables(body, name)
    roles = assign_roles(loaded, profile)
    report: dict = {
        "file_sha256": sha, "format": loaded.format, "as_of": as_of, "notes": loaded.notes,
        "tables": [
            {"table": r.table, "role": r.role, "how": r.how, "rows": len(loaded.tables.get(r.table, []))}
            for r in roles
        ],
        "held": False, "hold_reasons": [],
    }  # fmt: skip
    holds: list[str] = report["hold_reasons"]
    listing_roles = [r for r in roles if r.role == "listing" and r.table in loaded.tables]
    if not listing_roles:
        holds.append("no_listing_table")
    if any(r.how == "signature" for r in roles if r.role in ("listing", "published_rate")):
        holds.append("roles_unconfirmed")
    unknown = [r.table for r in roles if r.role == "unknown"]
    if unknown:
        report["unknown_tables"] = unknown
    listings: list[dict] = []
    if listing_roles:
        listings, clean_report = clean_file(
            loaded.tables[listing_roles[0].table], as_of=as_of, file_sha256=sha, gazetteer=gazetteer
        )
        report["listings"] = clean_report
        ids = {r["source_row_id"] for r in listings}
        for role in roles:
            if role.role == "duplicate_of_listing":
                inner = loaded.tables.get(role.table, [])
                missing = [
                    r.get("property_id", "") for r in inner if r.get("property_id", "") not in ids
                ]
                report.setdefault("duplicate_tables", {})[role.table] = {
                    "rows": len(inner),
                    "missing_ids": len(missing),
                }
    rates: list[dict] = []
    for role in roles:
        if role.role == "published_rate":
            rates += _rate_rows(
                role.table, loaded.tables.get(role.table, []), as_of, sha, date.fromisoformat(as_of)
            )
    columns = (
        {
            c
            for rows in [loaded.tables.get(listing_roles[0].table, [])[:50]]
            for r in rows
            for c in r
        }
        if listing_roles
        else set()
    )
    file_prof = file_profile(listings, columns=columns)
    gate_result = evaluate_gates(file_prof, previous, gates)
    new_columns = sorted(columns - set(previous.get("columns", []))) if previous else []
    anomalies = build_anomalies(
        listings, unknown_tables=report.get("unknown_tables", []), new_columns=new_columns
    )
    report["profile"] = file_prof
    report["gate_violations"] = [{"level": v.level, "text": v.text} for v in gate_result.violations]
    holds += [f"gate: {v.text}" for v in gate_result.violations if v.level == "hold"]
    report["anomalies"] = anomalies
    report["producer_report"] = producer_report(name, as_of, anomalies, rows=len(listings))
    report["held"] = bool(holds)
    return IntakeResult(listings, rates, report)
