#!/usr/bin/env bash
# Pull MacPc's promoter batches (public GujRERA project pages) from the PropertyAtlas repo and rebuild web/data/promoters.json.
# Read-only on GitHub; the output is a reviewable JSON in the web tree, shipped with the next release (no database is written).
set -euo pipefail
cd "$(dirname "$0")/.."
D="${1:-/tmp/atlas-promoter-batches}"; mkdir -p "$D"
for f in $(gh api repos/automationsbyelite/PropertyAtlas/contents/docs/promoters --jq '.[].name' | grep -E '^promoters_.*\.csv$'); do
  [ -s "$D/$f" ] || gh api "repos/automationsbyelite/PropertyAtlas/contents/docs/promoters/$f" -H "Accept: application/vnd.github.raw" > "$D/$f"
done
PYTHONPATH=src .venv/bin/python scripts/build_promoter_rollup.py "$D" ../web/data/promoters.json
