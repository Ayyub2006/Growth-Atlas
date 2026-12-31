#!/usr/bin/env bash
# Daily sweep: crawl each listed source one at a time (never in parallel), then project its new records. Sources: config/sweep_sources.txt
set -uo pipefail
cd "$(dirname "$0")/.."
status=0
# Mondays (UTC) are a full sweep: walk every page even where a page has nothing new, so listings the daily early-stop could miss are caught.
[ "$(date -u +%u)" = 1 ] && export ATLAS_FULL_SWEEP=1
while read -r source; do
  case "$source" in ""|\#*) continue ;; esac
  echo "{\"event\": \"sweep_start\", \"source\": \"$source\"}" >&2
  .venv/bin/python -m atlas_engine.cli run "$source" || status=$?
  .venv/bin/python -m atlas_engine.cli project "$source" || status=$?
done < config/sweep_sources.txt
echo "{\"stopped\": null, \"sweep_exit\": $status}"
exit 0  # per-source problems are in the logs and alerts; the supervisor schedules the next sweep either way
