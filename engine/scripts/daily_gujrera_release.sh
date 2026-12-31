#!/usr/bin/env bash
# Publish one non-personal GujRERA CSV per completed UTC day to a private prerelease data-drop-<day>.
# Usage: daily_gujrera_release.sh [--once]; loops every 10 minutes while the crawl process is alive.
# Needs: engine/.env, gh logged in. Never commits data to git. Full SHA-256 goes in the release notes.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
REPO=automationsbyelite/PropertyAtlas
OUT="$HOME/gujarat-realty/data-drops"
mkdir -p "$OUT"
PY=.venv/bin/python

completed_days() {  # UTC days with snapshots, before today
  docker exec atlas-pg psql -U atlas -d atlas -Atc \
    "select distinct (fetched_at at time zone 'UTC')::date from snapshot where source_id='gujrera' and status=200 and not evidence_only and (fetched_at at time zone 'UTC')::date < (now() at time zone 'UTC')::date order by 1"
}

publish_day() {
  local day=$1 file="$OUT/gujrera_projects_${day}.csv" tag="data-drop-${day}"
  gh release view "$tag" --repo "$REPO" --json assets --jq '.assets[].name' 2>/dev/null | grep -qx "gujrera_projects_${day}.csv" && return 0
  $PY -m atlas_engine.cli export-gujrera --date "$day" --out "$file" > "$OUT/export_${day}.json"
  local sha rows; sha=$(shasum -a 256 "$file" | cut -d' ' -f1); rows=$(( $(wc -l < "$file") - 1 ))
  local notes="GujRERA project detail export for UTC day ${day}: ${rows} rows (project and inventory rows), non-personal fields only. SHA-256: ${sha}  gujrera_projects_${day}.csv. Not for code."
  if gh release view "$tag" --repo "$REPO" >/dev/null 2>&1; then
    local body; body=$(gh release view "$tag" --repo "$REPO" --json body --jq .body)
    gh release edit "$tag" --repo "$REPO" --notes "${body}"$'\n'"${notes}" >/dev/null
    gh release upload "$tag" "$file" --repo "$REPO" >/dev/null
  else
    gh release create "$tag" "$file" --repo "$REPO" --prerelease --title "Data drop ${day} (GujRERA daily export)" --notes "$notes" >/dev/null
  fi
  echo "$(date -u +%FT%TZ) published $tag rows=$rows sha256=$sha"
}

while true; do
  for day in $(completed_days); do publish_day "$day"; done
  [ "${1:-}" = "--once" ] && exit 0
  pgrep -f 'atlas_engine.cli run gujrera' >/dev/null || { echo "crawl finished; final pass done"; exit 0; }
  sleep 600
done
