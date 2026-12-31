#!/usr/bin/env bash
# Deploy sequence for the Realty Atlas preview stack. Run on the compose host (ucrscraper) after rsync:
#   deploy/deploy.sh
# Order matters: images, then schema, then reference data, then published pages, then the services, then the canary.
# Never run inside the Lead Engine agent hours (14:00-23:00 UTC): starting these services counts as a deploy.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
P="${COMPOSE_PROJECT:-realty-atlas}"
[ -s "$ROOT/REVISION" ] || { echo "REFUSING: no REVISION file; deploy with deploy/sync.sh from the git checkout" >&2; exit 2; }
export REVISION="$(sed -n 1p "$ROOT/REVISION")"
[ "$(sed -n 2p "$ROOT/REVISION")" = clean ] || [ "${ALLOW_DIRTY:-}" = yes ] || { echo "REFUSING: REVISION says the tree was dirty (ALLOW_DIRTY=yes for a throwaway deploy)" >&2; exit 2; }
cd "$ROOT/platform"
hour="$(date -u +%H)"
if [ "$hour" -ge 14 ] && [ "$hour" -lt 23 ] && [ "${FORCE_IN_AGENT_HOURS:-}" != "yes" ]; then
  echo "REFUSING: $(date -u +%H:%M) UTC is inside the 14:00-23:00 agent window. Build and test in throwaway containers only." >&2
  exit 2
fi
avail="$(free -m | awk '/^Mem:/{print $7}')"
[ "$avail" -ge 2000 ] || { echo "REFUSING: only ${avail} MB available; a next build needs >= 2000" >&2; exit 2; }
jobs() { docker compose -p "$P" run --rm -T jobs atlas-platform "$@"; }

scope="$(sed -n 1p "$ROOT/DEPLOY_SCOPE" 2>/dev/null || echo full)"
if [ "$scope" = web ] && [ "${FULL_DEPLOY:-}" != yes ]; then
  # Only web/ and docs/ changed since the running revision: rebuild and restart web alone. The database, schema, seeds, published
  # views and the python services are exactly what the live revision already ran. (sync.sh decides; anything doubtful is "full".)
  echo "DEPLOY_SCOPE web: building and restarting web only"
  DOCKER_BUILDKIT=1 docker compose -p "$P" build web
  docker compose -p "$P" up -d --no-deps web
  docker compose -p "$P" restart pagecache >/dev/null 2>&1 || true   # empty the page cache: old pages point at chunks the new build lacks
  "$ROOT/deploy/canary.sh"
  "$ROOT/deploy/warm.sh" || true   # fill the page cache so the first visitor is fast; never fails a deploy
  rm -f "$ROOT/REVISION.STATUS"
  exit 0
fi
export DOCKER_BUILDKIT=1
docker compose -p "$P" build api admin web
docker compose -p "$P" up -d db
jobs migrate-db        # schema
jobs seed              # reference data (districts, localities...); idempotent, never overrides operator state
jobs publish           # recompute the published views
"$ROOT/deploy/install_basemap.sh" ${BASEMAP_SRC:+"$BASEMAP_SRC"}   # idempotent; skipped when the checksum is unchanged
# --profile analytics: the retention/rollup worker (analytics-maint) is part of every deploy, so it never runs a stale image
docker compose -p "$P" --profile analytics up -d
docker compose -p "$P" restart pagecache caddy >/dev/null 2>&1 || true   # fresh page cache; caddy re-reads its Caddyfile (admin API is off)
"$ROOT/deploy/canary.sh"
"$ROOT/deploy/warm.sh" || true   # fill the page cache so the first visitor is fast; never fails a deploy
# the containers now run REVISION: any "staged, not built" note from a refused deploy is obsolete (ERR-008)
rm -f "$ROOT/REVISION.STATUS"
