#!/usr/bin/env bash
# Real-file check of the /ad-assets route: put a tiny fixture WebP in the ad_assets volume (named by its sha256, like
# production files), then verify status, content type, immutable cache and nosniff through Caddy.
# Prints the path; run the browser test with AD_FIXTURE=<path> (see web/tests/e2e/ad-assets.spec.ts).
set -eu
P="${COMPOSE_PROJECT:-realty-atlas}"
BASE="${BASE_URL:-http://127.0.0.1:8088}"
# 1x1 transparent WebP
B64='UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA=='
tmp="$(mktemp)"; printf '%s' "$B64" | base64 -d > "$tmp"
sha="$(sha256sum "$tmp" | cut -d' ' -f1)"
docker run --rm -v "${P}_ad_assets":/t -v "$tmp":/src:ro alpine sh -c "cp /src /t/$sha.webp"
hdr="$(curl -sI "$BASE/ad-assets/$sha.webp" | tr -d '\r')"
fail=0
chk() { printf '%s' "$hdr" | grep -qi "$1" && echo "PASS  $2" || { echo "FAIL  $2"; fail=1; }; }
chk "^HTTP/.* 200" "fixture served with 200"
chk "^content-type: image/webp" "Content-Type from the extension (image/webp)"
chk "^cache-control: .*immutable" "immutable cache"
chk "^x-content-type-options: nosniff" "nosniff"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/ad-assets/$(printf 'b%.0s' $(seq 64)).webp")" = 404 ] && echo "PASS  unknown asset is 404" || { echo "FAIL  unknown asset"; fail=1; }
echo "AD_FIXTURE=/ad-assets/$sha.webp"
exit $fail
