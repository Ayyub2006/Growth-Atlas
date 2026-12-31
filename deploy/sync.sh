#!/usr/bin/env bash
# Run from the machine that has git (/root/PropertyAtlas): export the COMMITTED tree, record REVISION, rsync, deploy.
#   deploy/sync.sh [host:/opt/realty-atlas]      default ucrscraper:/opt/realty-atlas
# Only what is committed at HEAD is deployed (other agents' uncommitted work is never shipped). REVISION (line 1 =
# git rev-parse HEAD, line 2 = clean|dirty) is the single revision that the web runtime, the Lighthouse latest.json and
# deploy/launch_check.sh read. "dirty" is recorded when the working tree differs from HEAD in the deployed paths, as a
# warning that the deployed tree is not what is on disk here.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-ucrscraper:/opt/realty-atlas}"
HOST="${DEST%%:*}"; DIR="${DEST#*:}"
cd "$ROOT"
sha="$(git rev-parse HEAD)"
state=clean
[ -z "$(git status --porcelain -- web deploy docs platform ':!web/perf' | head -1)" ] || state=dirty
stage="$(mktemp -d)"; trap 'rm -rf "$stage"' EXIT
git archive HEAD web deploy docs platform | tar -x -C "$stage"
# Same agent-window rule as deploy.sh, checked BEFORE anything is copied (ERR-008: a refused deploy had already rsynced the
# new source and REVISION, so the host claimed a version it was not running).
if [ "${SYNC_ONLY:-0}" != 1 ] && [ "${DRY_RUN:-0}" != 1 ]; then
  h="$(date -u +%H)"
  if [ "$h" -ge 14 ] && [ "$h" -lt 23 ] && [ "${FORCE_IN_AGENT_HOURS:-}" != "yes" ]; then
    echo "REFUSING before sync: $(date -u +%H:%M) UTC is inside the 14:00-23:00 agent window; nothing copied." >&2; exit 2
  fi
fi
# Scope: "web" when everything changed since the revision the web container is RUNNING lies under web/ or docs/ (then deploy.sh
# builds and restarts only web and skips migrate, seed, publish); anything else, an unknown live revision, a leftover host
# status note, or FULL_DEPLOY=yes means "full". Fails safe to full.
scope=full
if [ "${DRY_RUN:-0}" != 1 ] && [ "${FULL_DEPLOY:-}" != yes ]; then
  live="$(ssh -o BatchMode=yes "$HOST" 'docker inspect -f "{{range .Config.Env}}{{println .}}{{end}}" realty-atlas-web-1 2>/dev/null | sed -n "s/^REVISION=//p"; cat '"$DIR"'/REVISION.STATUS 2>/dev/null | sed "s/^/STATUS:/"' 2>/dev/null || true)"
  liv="$(printf '%s\n' "$live" | grep -E '^[0-9a-f]{40}$' | head -1)"
  if [ -n "$liv" ] && ! printf '%s\n' "$live" | grep -q '^STATUS:' && git cat-file -e "$liv^{commit}" 2>/dev/null; then
    other="$(git diff --name-only "$liv" "$sha" | grep -vE '^(web/|docs/)' | head -1 || true)"
    [ -z "$other" ] && scope=web
  fi
fi
printf '%s\n' "$scope" > "$stage/DEPLOY_SCOPE"; echo "DEPLOY_SCOPE $scope"
printf '%s\nclean\n' "$sha" > "$stage/REVISION"  # the deployed tree IS the commit, so it is clean by construction
echo "REVISION $sha (deploying the committed tree; local working tree: $state)"
if [ "${DRY_RUN:-0}" != 1 ]; then rsync -a --exclude .env --exclude node_modules --exclude .next --exclude qa-shots "$stage/" "$DEST/"; fi
# A file deleted in git must disappear on the host too: plain rsync -a leaves it behind and it keeps being built (ERR-011: a deleted
# web/app/error.tsx kept shipping, so the "fixed" build still carried the racing error boundary). --delete runs per SOURCE tree only,
# never at the root and never in host-owned paths (.env, platform/data, web/perf, node_modules, web/public/map-assets).
# DRY_RUN=1 prints what would be deleted and stops.
for d in web/app web/components web/lib web/scripts web/tests web/public platform/src platform/migrations platform/tests platform/seeds platform/tools deploy; do
  [ -d "$stage/$d" ] || continue
  if [ "${DRY_RUN:-0}" = 1 ]; then rsync -a -n --delete --itemize-changes --exclude __pycache__ --exclude map-assets "$stage/$d/" "$DEST/$d/" | grep '^\*deleting' | sed "s|^|$d/ |" || true
  else rsync -a --delete --exclude __pycache__ --exclude map-assets "$stage/$d/" "$DEST/$d/"; fi
done
[ "${DRY_RUN:-0}" = 1 ] && exit 0
# The host now holds $sha as source but not yet as running containers: say so until deploy.sh's canary passes and removes
# this note (ERR-008; also covers SYNC_ONLY and a sync that starts at 13:59 and reaches deploy.sh after 14:00).
ssh "$HOST" "printf 'STAGED, NOT BUILT: %s (synced %s). Containers still run the previous build until deploy.sh completes.\n' '$sha' \"\$(date -u +%FT%TZ)\" > $DIR/REVISION.STATUS"
[ "${SYNC_ONLY:-0}" = 1 ] || ssh "$HOST" "cd $DIR && ./deploy/deploy.sh"
