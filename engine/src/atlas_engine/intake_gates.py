"""File-level quality gates, drift against the previous file, anomaly grouping and the producer-facing report.

A file that fails a `hold` gate is not blended; it gets a report instead. Everything is derived from the cleaned rows, so a new
producer needs no new code, only (optionally) a gates block in its profile.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

FILL_COLUMNS = ("price_inr", "area_sqft", "locality_id", "project_name", "bhk", "url_listing")
ANOMALY_FLAGS = (
    "locality:unmatched", "locality:city_level", "url:junk", "url:generic", "price:invalid", "price:source_zero",
    "price:missing", "area:repaired_from_display", "area:missing", "ppsf:outlier", "duplicate_in_file", "bhk:invalid",
    "source:unverified", "row:unparsed",
)  # fmt: skip
FIX_ADVICE = {
    "url:junk": "Provide a real listing URL or listing id on every row; the current value is not a usable address.",
    "url:generic": "Many rows share one category address; a per-listing URL or id is needed for identity and de-duplication.",
    "locality:unmatched": "Provide a locality id or latitude and longitude; these locality names are not in our reference list.",
    "locality:city_level": "The locality is only the city name; send the real locality (or keep it in the title consistently).",
    "price:invalid": "These prices are not numbers; send a plain numeric rupee value.",
    "price:source_zero": "A price of 0 was sent; leave it blank when the price is not known.",
    "price:missing": "Price is blank on these rows.",
    "area:repaired_from_display": "The numeric area disagrees with the displayed area and unit; we recomputed it. Send the unit used for the number.",
    "area:missing": "Area is blank or zero on these rows.",
    "ppsf:outlier": "These rows have a price per sq ft far from their city and type; check units (sq yd, sq m, acre) and scale.",
    "duplicate_in_file": "The same listing appears more than once in the file.",
    "bhk:invalid": "Bedrooms is not a plausible number.",
    "source:unverified": "The origin of these rows is not documented; say where the data comes from.",
    "row:unparsed": "These rows could not be read at all.",
    "unknown_tables": "These tables or sheets were not expected; tell us what they are.",
    "new_columns": "These columns are new compared with the previous file; tell us what they mean.",
}  # fmt: skip


@dataclass(frozen=True)
class Gates:
    required_columns: tuple[str, ...] = ()
    min_usable_rate: float = 0.4
    max_row_swing: float = 0.5
    max_fill_drop: float = 0.2


@dataclass(frozen=True)
class Violation:
    level: str  # hold | warn | info
    text: str


@dataclass
class GateResult:
    violations: list[Violation] = field(default_factory=list)

    @property
    def hold(self) -> bool:
        return any(v.level == "hold" for v in self.violations)


def file_profile(rows: list[dict], *, columns: set[str]) -> dict:
    count = len(rows)
    usable = sum(1 for r in rows if r.get("usable") == "true")
    return {
        "rows": count,
        "usable_rate": usable / count if count else 0.0,
        "fill": {
            c: (sum(1 for r in rows if r.get(c)) / count if count else 0.0) for c in FILL_COLUMNS
        },
        "columns": sorted(columns),
    }


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def evaluate_gates(profile: dict, previous: dict | None, gates: Gates) -> GateResult:
    result = GateResult()
    add = result.violations.append
    if profile["rows"] == 0:
        add(Violation("hold", "empty file: no rows"))
    missing = [c for c in gates.required_columns if c not in profile["columns"]]
    if missing:
        add(Violation("hold", f"required columns missing: {', '.join(missing)}"))
    if profile["rows"] and profile["usable_rate"] < gates.min_usable_rate:
        add(
            Violation(
                "hold",
                f"usable rate {_pct(profile['usable_rate'])} is below {_pct(gates.min_usable_rate)}",
            )
        )
    if previous:
        swing = abs(profile["rows"] - previous["rows"]) / max(previous["rows"], 1)
        if swing > gates.max_row_swing:
            add(
                Violation(
                    "hold",
                    f"row count changed {_pct(swing)} ({previous['rows']} to {profile['rows']})",
                )
            )
        for column, old in previous.get("fill", {}).items():
            new = profile["fill"].get(column, 0.0)
            if old - new > gates.max_fill_drop:
                add(Violation("warn", f"{column} fill dropped from {_pct(old)} to {_pct(new)}"))
        new_cols = sorted(set(profile["columns"]) - set(previous.get("columns", [])))
        gone = sorted(set(previous.get("columns", [])) - set(profile["columns"]))
        if new_cols:
            add(Violation("info", f"new columns: {', '.join(new_cols)}"))
        if gone:
            add(Violation("warn", f"columns gone: {', '.join(gone)}"))
    return result


def build_anomalies(
    rows: list[dict], *, unknown_tables: list[str], new_columns: list[str]
) -> list[dict]:
    anomalies = []
    for flag in ANOMALY_FLAGS:
        hits = [r for r in rows if flag in (r.get("flags") or "").split("|")]
        if not hits:
            continue
        entry = {
            "kind": flag,
            "count": len(hits),
            "examples": [h.get("title") or h.get("source_row_id", "") for h in hits[:3]],
        }
        if flag in ("locality:unmatched", "locality:city_level"):
            entry["top"] = Counter(h.get("locality", "") for h in hits).most_common(5)
        anomalies.append(entry)
    if unknown_tables:
        anomalies.append(
            {"kind": "unknown_tables", "count": len(unknown_tables), "examples": unknown_tables[:5]}
        )
    if new_columns:
        anomalies.append(
            {"kind": "new_columns", "count": len(new_columns), "examples": new_columns[:10]}
        )
    return anomalies


def producer_report(producer: str, as_of: str, anomalies: list[dict], *, rows: int) -> str:
    lines = [
        f"# Data quality report: {producer}, file of {as_of}",
        "",
        f"Rows received: {rows}.",
        "",
    ]
    if not anomalies:
        return "\n".join([*lines, "No defects found."])
    lines.append("What we found and what to fix at the source:")
    for a in sorted(anomalies, key=lambda x: -x["count"]):
        lines.append(f"- {a['kind']}: {a['count']} rows. {FIX_ADVICE.get(a['kind'], '')}")
        if a.get("top"):
            lines.append("  most common: " + ", ".join(f"{name} ({n})" for name, n in a["top"]))
        if a["examples"]:
            lines.append("  examples: " + "; ".join(str(e) for e in a["examples"]))
    lines += [
        "",
        "Every listing needs: a listing URL or id, a scrape date, a locality id or coordinates, the area basis and the price basis.",
    ]
    return "\n".join(lines)
