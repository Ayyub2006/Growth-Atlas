#!/bin/bash
# Twice-monthly full Gujarat export (1st and 16th), per Atlas's request 2026-12-08.
# Runs export_drop.py in full mode (not delta) so Atlas gets a complete snapshot with
# consistent record keys, then marks the drop as delivered once uploaded.
set -euo pipefail

ENGINE_DIR="/Users/Nash Nazar/gujarat-realty/engine"
cd "$ENGINE_DIR"
set -a
. ./.env
set +a

DAY=$(date +%Y-%m-%d)
OUT_DIR="/private/tmp/gujarat_full_export_${DAY}"
DROP_NAME="intake_gujarat_delta_$(date +%Y%m%d)"

.venv/bin/python scripts/export_drop.py "$OUT_DIR" "$DAY" --best-parse

ZIP_PATH="/private/tmp/${DROP_NAME}.zip"
cd "$OUT_DIR" && zip -q -r "$ZIP_PATH" .

cd "$ENGINE_DIR"
gh release create "$DROP_NAME" "$ZIP_PATH" \
  --repo automationsbyelite/PropertyAtlas \
  --prerelease \
  --title "Gujarat full export - $DAY" \
  --notes "Twice-monthly full Gujarat snapshot (scheduled 1st/16th). All districts, sale/rent/plots/commercial, same record keys as previous drops so observations accumulate."

.venv/bin/python scripts/export_drop.py --mark "$OUT_DIR" "$DROP_NAME"

echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) gujarat full export done: $DROP_NAME" >> /private/tmp/gujarat_full_export.log
