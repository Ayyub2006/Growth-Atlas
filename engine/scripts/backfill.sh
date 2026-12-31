#!/usr/bin/env bash
# Usage: scripts/backfill.sh <source> [more sources...]  Backfill sources one at a time: crawl in chunks of 50 pages, project after each chunk,
# move on when the queue is empty or today's budget is used. The daily portal_sweep carries on whatever is left tomorrow.
cd "$(dirname "$0")/.." && set -a && . ./.env && set +a
for source in "$@"; do
  for i in $(seq 1 60); do
    out=$(.venv/bin/python -m atlas_engine.cli run "$source" --max-items 50 2>&1 | tail -1)
    .venv/bin/python -m atlas_engine.cli project "$source" >/dev/null 2>&1
    reason=$(echo "$out" | python3 -c "import sys,json; print(json.loads(sys.stdin.read()).get('stopped_reason'))" 2>/dev/null)
    n=$(docker exec atlas-pg psql -U atlas -d atlas -Atc "select count(*) from listing_latest where source_id='$source'")
    echo "$(date -u +%H:%MZ) $source chunk $i: unique=$n stopped=$reason"
    [ "$reason" != "max_items" ] && break
  done
  echo "DONE $source ($reason) unique=$n"
done
echo "CHAIN FINISHED"
