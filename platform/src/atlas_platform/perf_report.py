"""Read-only view of the Lighthouse results written by web/scripts/lh-summary.mjs.

Reads JSON files only (PERF_DIR/latest.json and PERF_DIR/history/*.json); nothing is computed beyond the
gate comparison and the sparkline points. A missing or unreadable file renders as "no run yet", never an error.
"""

import json
import os
from pathlib import Path

GATES = {  # category -> minimum score (0-100). Performance depends on the preset.
    "accessibility": 100,
    "best_practices": 100,
    "seo": 100,
}
PERF_GATE = {"mobile": 95, "desktop": 98}
HISTORY_RUNS = 10


def perf_dir() -> Path:
    return Path(os.environ.get("PERF_DIR", "/run/atlas/perf"))


def _read(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def gate_status(row: dict) -> dict[str, str]:
    """ok | miss | expected (an SEO miss on a page that is noindex by design)."""
    out = {
        "performance": "ok"
        if row.get("performance", 0) >= PERF_GATE.get(row.get("form"), 100)
        else "miss"
    }
    for key, minimum in GATES.items():
        if row.get(key, 0) >= minimum:
            out[key] = "ok"
        elif key == "seo" and row.get("noindex_by_design"):
            out[key] = "expected"
        else:
            out[key] = "miss"
    return out


def sparkline(values: list[int], width: int = 120, height: int = 28) -> str:
    """SVG points for scores 0-100; empty when there is nothing to draw."""
    if len(values) < 2:
        return ""
    step = width / (len(values) - 1)
    return " ".join(
        f"{i * step:.1f},{height - (v / 100) * height:.1f}" for i, v in enumerate(values)
    )


def run_state(latest: dict) -> str:
    """none | incomplete | fail | pass. Only a complete run with gate=pass is ever "pass"."""
    if latest.get("complete") is not True:
        return "incomplete"
    return "pass" if latest.get("gate") == "pass" else "fail"


def load(directory: Path | None = None) -> dict:
    base = directory or perf_dir()
    latest = _read(base / "latest.json")
    if not isinstance(latest, dict) or not isinstance(latest.get("results"), list):
        return {"latest": None, "rows": [], "state": "none"}
    history = []
    hist_dir = base / "history"
    if hist_dir.is_dir():
        for p in sorted(hist_dir.glob("*.json"))[-HISTORY_RUNS:]:
            run = _read(p)
            if isinstance(run, dict) and isinstance(run.get("results"), list):
                history.append(run)
    rows = []
    try:
        for r in latest["results"]:
            series = [
                h_row["performance"]
                for h in history
                for h_row in h["results"]
                if h_row.get("page") == r.get("page")
                and h_row.get("form") == r.get("form")
                and isinstance(h_row.get("performance"), (int, float))
            ]
            rows.append(
                {**r, "gates": gate_status(r), "spark": sparkline(series), "runs": len(series)}
            )
    except (TypeError, ValueError, AttributeError):  # a malformed file must not become a 500
        return {"latest": None, "rows": [], "state": "none"}
    return {"latest": latest, "rows": rows, "state": run_state(latest)}
