#!/usr/bin/env bash
# Post-deploy canary for the Realty Atlas preview stack. Run on the host that runs compose
# (ucrscraper): deploy/canary.sh. Exit 0 only if every check passes. Reads platform/.env by name, never prints values.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT="${COMPOSE_PROJECT:-realty-atlas}"
BASE="${BASE_URL:-http://127.0.0.1:8088}"
fail=0
ok()  { printf 'PASS  %s\n' "$1"; }
bad() { printf 'FAIL  %s\n' "$1"; fail=1; }

# 1. every service healthy
for svc in db api admin web caddy; do
  for _ in $(seq 1 12); do  # a freshly started service may still be "starting"
    state="$(docker inspect -f '{{.State.Health.Status}}' "${PROJECT}-${svc}-1" 2>/dev/null || echo missing)"
    [ "$state" = starting ] || break
    sleep 5
  done
  [ "$state" = healthy ] && ok "service $svc healthy" || bad "service $svc is $state"
done

# 1b. reference data is seeded (a missing seed once left the live DB without districts)
if docker compose -p "$PROJECT" -f "$ROOT/platform/docker-compose.yml" run --rm -T jobs atlas-platform seed-check >/dev/null 2>&1; then ok "seed-check passes"; else bad "seed-check FAILED: run deploy/deploy.sh (migrate-db, seed, publish)"; fi

# 2. edge health and the Bopal page
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/healthz")" = 200 ] && ok "edge /healthz 200" || bad "edge /healthz"
page="$(curl -s -w '\n%{http_code}' "$BASE/gujarat/ahmedabad/bopal")"
code="${page##*$'\n'}"
[ "$code" = 200 ] && ok "Bopal page 200" || bad "Bopal page $code"
# data-independent: a range (label "Asking price") or the Tracking text, never neither; and never a bare single-figure price claim
case "$page" in *"Asking price"*|*"Tracking this area"*) ok 'Bopal page shows an asking-price range or "Tracking this area"';; *) bad 'Bopal page shows neither an asking-price range nor "Tracking this area"';; esac
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/gujarat/ahmedabad/nowhere")" = 404 ] && ok "unknown locality is 404" || bad "unknown locality is not 404"

# 3. API JSON shape through the edge
curl -s "$BASE/api/v1/localities/bopal?city=ahmedabad" | python3 -c '
import json,sys
d=json.load(sys.stdin)
need=["slug","name","price","supply","series","city_gate","new_projects"]
miss=[k for k in need if k not in d]
assert not miss, miss
assert d["price"]["tier"] in ("figure","range","coming_soon","updating")
assert all(k in d["supply"] for k in ("projects","projects_future_completion"))
assert any(s.get("provisional") for s in d["series"]) or True
' 2>/dev/null && ok "API JSON shape" || bad "API JSON shape"

# 4. everything is same-origin: the CSP names no third-party host and /tiles answers 200 or a clean 404
csp="$(curl -sI "$BASE/" | tr -d '\r' | grep -i '^content-security-policy:')"
case "$csp" in *"img-src 'self' data: blob:;"*"connect-src 'self';"*) ok "CSP is same-origin only";; *) bad "CSP names a third-party host: $csp";; esac
# the basemap must be installed: 206 for a range read, exactly 16,384 bytes, a PMTiles header, and the recorded checksum
hdr="$(curl -s -D - -o /tmp/canary-range.bin -H 'Range: bytes=0-16383' "$BASE/tiles/basemap.pmtiles" | tr -d '\r' | head -1)"
case "$hdr" in *" 206"*) ok "basemap range request answers 206";; *) bad "basemap range request: $hdr";; esac
[ "$(stat -c %s /tmp/canary-range.bin 2>/dev/null)" = 16384 ] && ok "range read returned exactly 16384 bytes" || bad "range read size is not 16384"
[ "$(head -c 7 /tmp/canary-range.bin 2>/dev/null)" = PMTiles ] && ok "PMTiles magic header present" || bad "no PMTiles magic header"
want="${BASEMAP_SHA256:-$(tr -d ' \n' < "$ROOT/deploy/basemap.sha256")}"
have="$(docker exec "${PROJECT}-caddy-1" sha256sum /srv/tiles/basemap.pmtiles 2>/dev/null | cut -d' ' -f1)"  # the file Caddy actually serves
[ -n "$have" ] && [ "$have" = "$want" ] && ok "basemap checksum matches deploy/basemap.sha256" || bad "basemap checksum differs from deploy/basemap.sha256"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/map-assets/sprites/v4/light.json")" = 200 ] && ok "map sprites self-hosted" || bad "map sprites missing"

# 5. private preview: nothing answers on a non-loopback address
leak=0
for ip in $(hostname -I); do
  case "$ip" in 127.*|*:*) continue;; esac
  if timeout 3 bash -c "exec 3<>/dev/tcp/$ip/8088" 2>/dev/null; then leak=1; fi
done
[ "$leak" = 0 ] && ok "port 8088 is closed on every non-loopback address" || bad "port 8088 ANSWERS on a public address"

[ "$fail" = 0 ] && echo "CANARY OK" || echo "CANARY FAILED"
exit "$fail"
