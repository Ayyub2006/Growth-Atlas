#!/usr/bin/env bash
# Build + start the web app for LOCAL e2e on :3123, configured like production where the app itself decides:
#   SITE_URL  -> canonicals/sitemap use the local origin (else they point at the http://127.0.0.1:8088 fallback, lib/seo.ts)
#   API_URL   -> server-side data from production
# Still NOT like production (edge-only, verify on the live origin instead): the same-origin /api/v1 proxy used by client
# components (search, Budget Lens, login refusal) and the CSP/security headers.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${PORT:-3123}"; export SITE_URL="http://127.0.0.1:$PORT" API_URL="${API_URL:-https://growthatlas.in}"
pid="$(ss -ltnp 2>/dev/null | grep ":$PORT " | grep -oE 'pid=[0-9]+' | cut -d= -f2 | head -1 || true)"; [ -n "$pid" ] && kill "$pid" && sleep 1
# keep the previous build OUTSIDE the repo: generated files inside it are scanned by the commit hooks (semgrep at ~280% CPU)
BACKUP="${TMPDIR:-/tmp}/atlas-next-prev"; rm -rf "$BACKUP"; [ -d .next ] && mv .next "$BACKUP"
npx next build > "${LOG:-/tmp/local-e2e-build.log}" 2>&1 || { tail -5 "${LOG:-/tmp/local-e2e-build.log}"; exit 1; }
nohup npx next start -p "$PORT" > /dev/null 2>&1 &
for _ in $(seq 1 60); do curl -s -o /dev/null -w '%{http_code}' "$SITE_URL/" | grep -q 200 && { echo "ready $SITE_URL ($(git rev-parse --short HEAD))"; exit 0; }; sleep 1; done
echo "server did not come up" >&2; exit 1
