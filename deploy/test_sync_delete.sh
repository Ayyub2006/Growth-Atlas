#!/usr/bin/env bash
# Guard for ERR-011: sync.sh must remove a file deleted in git (web/app/error.tsx kept shipping because rsync had no --delete),
# and must NOT touch host-only paths. Runs against a throwaway git repo and a local DEST; no ssh, no deploy. Exit 0 = pass.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
repo="$t/repo"; dest="$t/dest"
mkdir -p "$repo/deploy" "$repo/web/app" "$repo/web/public" "$repo/docs" "$repo/platform" "$dest"
cp "$here/sync.sh" "$repo/deploy/sync.sh"
echo a > "$repo/web/app/keep.tsx"; echo b > "$repo/web/app/error.tsx"; echo l > "$repo/web/public/logo.svg"; echo d > "$repo/docs/x.md"; echo p > "$repo/platform/p.txt"
git -C "$repo" init -q && git -C "$repo" add -A && git -C "$repo" -c user.name=t -c user.email=t@t commit -qm one
SYNC_ONLY=1 "$repo/deploy/sync.sh" "$dest" >/dev/null
[ -f "$dest/web/app/error.tsx" ] || { echo "FAIL setup: error.tsx was not synced"; exit 1; }
# host-only state that git does not know
mkdir -p "$dest/web/public/map-assets" "$dest/platform/data" "$dest/web/perf"
echo m > "$dest/web/public/map-assets/tile.bin"; echo e > "$dest/.env"; echo x > "$dest/platform/data/db"; echo q > "$dest/web/perf/latest.json"
git -C "$repo" rm -q web/app/error.tsx && git -C "$repo" -c user.name=t -c user.email=t@t commit -qm two
DRY_RUN=1 "$repo/deploy/sync.sh" "$dest" | grep -q 'web/app/ .*error.tsx' || { echo "FAIL: dry run did not list the deletion"; exit 1; }
[ -f "$dest/web/app/error.tsx" ] || { echo "FAIL: dry run deleted"; exit 1; }
SYNC_ONLY=1 "$repo/deploy/sync.sh" "$dest" >/dev/null
[ ! -e "$dest/web/app/error.tsx" ] || { echo "FAIL: deleted file survived the sync"; exit 1; }
[ -f "$dest/web/app/keep.tsx" ] || { echo "FAIL: tracked file lost"; exit 1; }
for f in web/public/map-assets/tile.bin .env platform/data/db web/perf/latest.json; do [ -f "$dest/$f" ] || { echo "FAIL: host-only $f was deleted"; exit 1; }; done
echo "PASS sync delete guard"
