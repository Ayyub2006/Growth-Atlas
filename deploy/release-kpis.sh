#!/usr/bin/env bash
# Release KPIs from the receipts (measured, never assumed): deploy time (START -> DEPLOYED), live-suite time (DEPLOYED -> LIVE SUITE), outcome counts.
#   deploy/release-kpis.sh [receipts-dir]     default /root/atlas-release/receipts
set -euo pipefail
D="${1:-/root/atlas-release/receipts}"
python3 - "$D" <<'PY'
import glob, re, sys, statistics as st
from datetime import datetime
def ts(l): return datetime.strptime(l[:20], "%Y-%m-%dT%H:%M:%SZ")
deploy, suite, states = [], [], {}
for f in sorted(glob.glob(sys.argv[1] + "/release-*.txt")):
    L = open(f, errors="replace").read().splitlines()
    t0 = next((ts(l) for l in L if " START target=" in l), None)
    t1 = next((ts(l) for l in L if " DEPLOYED " in l), None)
    t2 = next((ts(l) for l in L if " LIVE SUITE " in l), None)
    end = next((re.search(r"END state=(\S+)", l).group(1) for l in L if " END state=" in l), "no END (aborted or running)")
    states[end] = states.get(end, 0) + 1
    if t0 and t1: deploy.append((t1 - t0).total_seconds())
    if t1 and t2: suite.append((t2 - t1).total_seconds())
def row(name, xs):
    if not xs: return f"{name}: no data"
    xs = sorted(xs); p95 = xs[min(len(xs) - 1, int(0.95 * len(xs)))]
    return f"{name}: n={len(xs)} median {st.median(xs):.0f}s p95 {p95:.0f}s min {xs[0]:.0f}s max {xs[-1]:.0f}s"
print(row("deploy (start -> deployed)", deploy)); print(row("live suite (deployed -> suite end)", suite))
print("outcomes: " + ", ".join(f"{k} {v}" for k, v in sorted(states.items())))
PY
