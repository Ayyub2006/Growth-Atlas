#!/usr/bin/env bash
# Daily Jantri job: list pending districts (talukas and villages), then collect rates, at most ~3,000 requests a UTC day.
# Resumable (progress is in jantri_node / jantri_rate); stops by itself when nothing is pending or on a challenge page.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
PY=.venv/bin/python
PSQL="docker exec atlas-pg psql -U atlas -d atlas -Atc"
PRIORITY="'AHMEDABAD','GANDHINAGAR','VADODARA','SURAT','RAJKOT'"

while true; do
  # 1 districts whose talukas and villages are not listed yet (about 60 requests each)
  for code in $($PSQL "select code from jantri_node where level='district' and status='pending' order by (name in ($PRIORITY)) desc, name limit 40"); do
    $PY -m atlas_engine.cli jantri-catalogue --district "$code" --max-requests 400 || { echo "catalogue stopped for $code"; exit 1; }
  done
  # 2 rates: first district with pending villages, priority districts first
  code=$($PSQL "select split_part(n.node_id,':',2) from jantri_node n join jantri_node d on d.node_id='d:'||split_part(n.node_id,':',2) where n.level='village' and n.rates_status='pending' order by (d.name in ($PRIORITY)) desc, d.name limit 1")
  [ -z "$code" ] && { echo "nothing pending; finished"; exit 0; }
  echo "$(date -u +%FT%TZ) rates for district $code"
  $PY -m atlas_engine.cli jantri-rates --district "$code" --max-requests 2700 || { echo "rates stopped (challenge?)"; exit 1; }
  # wait for the next UTC day so the daily cap holds
  sleep $(( 86400 - $(date -u +%s) % 86400 + 60 ))
done
