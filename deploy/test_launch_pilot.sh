#!/usr/bin/env bash
# Integration test for launch_check items 1-3 (pilot advertisers, verified lead, impressions) in THROWAWAY databases.
# Run on the compose host: deploy/test_launch_pilot.sh. Positive: a seeded passing pilot reports OK for 1-3.
# Negative: a missing placement, a missing lead and an empty database each report NOT OK (fail closed).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
P="${COMPOSE_PROJECT:-realty-atlas}"
ok=0
db() { docker exec "${P}-db-1" psql -U atlas -d "$1" -Atq -c "$2"; }
mk() {
  db postgres "create database $1" >/dev/null
  ( cd "$ROOT/platform" && docker compose -p "$P" run --rm -T jobs sh -c "DATABASE_URL=\"postgresql://atlas:\$ATLAS_PG_PASSWORD@db:5432/$1\" atlas-platform migrate-db" >/dev/null 2>&1 )
}
drop() { db postgres "drop database if exists $1 with (force)" >/dev/null; }
seed() { # 5 active broker advertisers, each with an approved verified ad on a live placement, 1 lead, 1 impression
  db "$1" "
  insert into ads.advertiser (name, kind) select 'Pilot ' || g, 'broker' from generate_series(1,5) g;
  insert into ads.ad (advertiser_id, kind, slot, headline, cta_url, rera_agent_no, agent_verified_at, status)
    select id, 'broker', 'strip', 'Headline ' || id, 'https://example.com/' || id, 'A' || id, now(), 'approved' from ads.advertiser;
  insert into ads.placement (ad_id, page_path, slot, lane, during) select id, 'gujarat/ahmedabad/bopal', 'strip', (id - 1)::int % 5, daterange(current_date - 1, current_date + 30) from ads.ad;
  insert into ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket, visible_ms, visible_ratio)
    select 's1', 'gujarat/ahmedabad/bopal', 'strip', min(id), 'impression', date_trunc('minute', now()), 1500, 0.8 from ads.ad;
  insert into ads.ad_event (session_id, page_path, slot, ad_id, event_type, minute_bucket)
    select 's1', 'gujarat/ahmedabad/bopal', 'strip', min(id), 'lead_submitted', date_trunc('minute', now()) from ads.ad;" >/dev/null
}
check() { LAUNCH_DB="$1" LAUNCH_SKIP_DB=0 PERF_JSON=/nonexistent GEO_FILE=/nonexistent REVISION_FILE=/nonexistent "$ROOT/deploy/launch_check.sh" 2>&1 | grep -E "^(OK|NOT OK) +[123] "; }
expect() { local name="$1" pat="$2" out="$3"; if printf '%s' "$out" | grep -qE "$pat"; then echo "PASS  $name"; else echo "FAIL  $name"; printf '%s\n' "$out" | sed 's/^/      /'; ok=1; fi; }

A="lp_pos_$$"; B="lp_neg_$$"; C="lp_empty_$$"
trap 'drop "$A"; drop "$B"; drop "$C"' EXIT
mk "$A"; seed "$A"
out="$(check "$A")"
expect "positive: 5 pilot advertisers" "^OK      1 " "$out"
expect "positive: verified lead" "^OK      2 " "$out"
expect "positive: impressions in 7 days" "^OK      3 " "$out"

mk "$B"; seed "$B"
db "$B" "delete from ads.placement where id = (select min(id) from ads.placement)" >/dev/null
db "$B" "delete from ads.ad_event where event_type = 'lead_submitted'" >/dev/null
out="$(check "$B")"
expect "negative: 4 live advertisers is NOT OK" "NOT OK  1 .*: 4 " "$out"
expect "negative: no lead is NOT OK" "NOT OK  2 .*: 0 " "$out"
expect "negative: impressions still counted" "^OK      3 " "$out"

db postgres "create database $C" >/dev/null
out="$(check "$C")"
expect "empty database fails closed" "NOT OK  1 .*no ads.advertiser table" "$out"
exit $ok
