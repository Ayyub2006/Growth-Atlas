#!/usr/bin/env bash
# Warm the page cache: fetch every public URL listed in the sitemaps through the live site, so the first visitor after a deploy, a merge or an expiry
# gets a cached copy (milliseconds) instead of a cold render (~2 s). Cheap by design: 2 parallel fetches, a pause between, one pass.
# Usage: deploy/warm.sh [base-url]   (default https://growthatlas.in; run from deploy.sh after the canary, and from cron every 4 min, which also keeps the Cloudflare edge copy warm)
set -u
BASE="${1:-https://growthatlas.in}"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
for s in country state city area; do
  curl -fsS --max-time 20 "$BASE/sitemaps/$s" 2>/dev/null | grep -o '<loc>[^<]*' | sed 's/<loc>//'
done | sed "s#^https\?://[^/]*#$BASE#" | sort -u > "$tmp"
n="$(wc -l < "$tmp")"
[ "$n" -gt 0 ] || { echo "warm: no URLs from sitemaps at $BASE"; exit 1; }
xargs -a "$tmp" -P 2 -I{} sh -c 'curl -s -o /dev/null --max-time 30 "{}"; sleep 0.3'
echo "warm: $n pages fetched from $BASE"
