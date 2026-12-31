#!/usr/bin/env bash
# After a collection round: re-parse where the adapter changed, project every source into typed rows, rebuild the place registry
# from stored data, and resolve every listing to its place. Safe to rerun: every step is idempotent or rebuilt from stored data.
#   finalize_collection.sh
# Every step's full output goes to a log; a failing step stops the script and prints the log tail, never a silent exit.
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
PY=.venv/bin/python
LOG_DIR="${TMPDIR:-/tmp}/atlas-finalize-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$LOG_DIR"

step() { # step <name> <command...>: run, keep the output, show the last line, stop loudly on failure
  local name="$1"; shift
  echo "== $name"
  if ! "$@" > "$LOG_DIR/${name// /_}.log" 2>&1; then
    echo "FAILED: $name (exit $?). Last lines of $LOG_DIR/${name// /_}.log:" >&2
    tail -20 "$LOG_DIR/${name// /_}.log" >&2
    exit 1
  fi
  tail -1 "$LOG_DIR/${name// /_}.log" | cut -c1-220
}

for source in squareyards_projects squareyards_rent; do
  step "reparse $source" $PY -m atlas_engine.cli reparse "$source"
done
for source in houssed squareyards_projects squareyards_rent squareyards magicbricks magicbricks_rent magicbricks_commercial proptiger indiaproperty; do
  step "project $source" $PY -m atlas_engine.cli project "$source"
done
step "project gujrera" $PY -m atlas_engine.cli project-gujrera
step "build places" $PY scripts/build_places.py
grep -E "observations|discovered" "$LOG_DIR/build_places.log" | cut -c1-200
step "resolve listings" $PY scripts/resolve_places.py
cat "$LOG_DIR/resolve_listings.log"
echo "logs: $LOG_DIR"
