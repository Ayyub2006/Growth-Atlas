#!/usr/bin/env bash
# Public-launch gate (Plan 2, spec 16b.5 Phase 2). Every numbered check below must be OK before PUBLIC_LAUNCH may be set to true
# or a public hostname added. House "Advertise here" placeholders never count. Exit 0 = READY, 1 = NOT READY.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT="${COMPOSE_PROJECT:-realty-atlas}"
LAUNCH_DB="${LAUNCH_DB:-atlas}"
psql_q() { docker exec "${PROJECT}-db-1" psql -U atlas -d "$LAUNCH_DB" -Atc "$1" 2>/dev/null; }
exists() { [ "$(psql_q "select to_regclass('$1') is not null")" = t ]; }
fail=0
check() { # name "schema.table ..." query-returning-a-count minimum. Any missing table fails closed.
  local name="$1" tables="$2" q="$3" min="$4" n t
  for t in $tables; do
    if ! exists "$t"; then printf 'NOT OK  %s: no %s table (fails closed)\n' "$name" "$t"; fail=1; return; fi
  done
  n="$(psql_q "$q")"; n="${n:-0}"
  case "$n" in ''|*[!0-9]*) printf 'NOT OK  %s: query failed (fails closed)\n' "$name"; fail=1; return;; esac
  if [ "$n" -ge "$min" ]; then printf 'OK      %s: %s (need >= %s)\n' "$name" "$n" "$min"; else printf 'NOT OK  %s: %s (need >= %s)\n' "$name" "$n" "$min"; fail=1; fi
}
[ "${LAUNCH_SKIP_DB:-}" = 1 ] || {
# 1. pilot: >= 5 active advertisers, each with >= 1 approved, verified ad on a live placement (ads schema, migration 0020)
check "1 pilot advertisers with an approved, verified ad on a live placement" "ads.advertiser ads.ad ads.placement" \
  "select count(*) from (select a.id from ads.advertiser a join ads.ad d on d.advertiser_id = a.id and d.status = 'approved' and ads.is_verified(d.kind, d.rera_project_no, d.agent_verified_at) join ads.placement p on p.ad_id = d.id and p.during @> (now() AT TIME ZONE 'Asia/Kolkata')::date and ads.is_locality_page(p.page_path) where a.status = 'active' group by a.id) x" 5
# 2. a lead recorded through the trusted path (ads.ad_event lead_submitted is written only by record_verified_lead)
check "2 verified lead recorded" "ads.ad_event" "select count(*) from ads.ad_event where event_type = 'lead_submitted'" 1
# 3. viewable impressions in the last 7 days (the table CHECK already requires >= 1 s and >= 50% visible)
check "3 viewable impressions in the last 7 days" "ads.ad_event" "select count(*) from ads.ad_event where event_type = 'impression' and minute_bucket > now() - interval '7 days'" 1
}
geo="${GEO_FILE:-$ROOT/docs/platform/GEO_SOURCES.md}"
shipped_geo="$(find "${GEO_DIR:-$ROOT/web/public/geo}" -maxdepth 1 -name '*.json' ! -name 'PROVENANCE.json' 2>/dev/null | head -1)"
# Scoped to geometry actually SHIPPED: with no boundary file in the served tree there is nothing to prove (withheld, see
# web/lib/geo-shipped.ts); the moment a file returns to web/public/geo the full receipt check below applies again.
if [ -z "$shipped_geo" ]; then printf 'OK      4 boundary provenance: no boundary geometry shipped (withheld until a licensed source; basemap credited)\n'
elif [ ! -f "$geo" ]; then printf 'NOT OK  4 boundary provenance: %s missing\n' "$geo"; fail=1
else
  # Removing the word UNKNOWN is not provenance, and this gate cannot PROVE a source is genuine: it checks that a receipt is consistent
  # with the bytes shipped, that the SOURCE ARTIFACT it names is present with the digest it claims, and that a human wrote a dated
  # evidence note (incl. Vav-Tharad for districts). A fabricated receipt plus a fabricated artifact and note would still pass; the
  # control against that is the human review of the evidence note. Survey of India marks the Vav-Tharad boundary unverified and bars
  # reproduction without written permission; geoBoundaries ADM1 is 2011 data: neither proves the 34th district by itself.
  geo_dir="${GEO_DIR:-$ROOT/web/public/geo}"; geo_prov="${GEO_PROVENANCE_JSON:-$ROOT/web/public/geo/PROVENANCE.json}"
  if [ ! -s "$geo_prov" ]; then printf 'NOT OK  4 boundary provenance: no machine-readable receipt (%s missing)\n' "$geo_prov"; fail=1
  else
    geo_src="${GEO_SOURCE_DIR:-$ROOT/web/geo-source}"  # source artifacts + evidence notes: in the repo, NOT served (13 MB)
    verdict="$(python3 - "$geo_prov" "$geo_dir" "$geo" "$geo_src" <<'PY'
import hashlib, json, os, re, sys
try:
    d = json.load(open(sys.argv[1])).get("files", {})
except (OSError, ValueError, AttributeError):
    print("unreadable receipt"); raise SystemExit
manifest = open(sys.argv[3], encoding="utf-8").read().splitlines()
shipped = sorted(n for n in os.listdir(sys.argv[2]) if n.endswith(".json") and n != "PROVENANCE.json")
for name in shipped:  # EVERY shipped geometry file (states, districts, city wards, area outlines ...) needs its own proof
    want = 34 if name == "districts.json" else None
    rows = [l for l in manifest if l.startswith(f"| `web/public/geo/{name}`")]
    if not rows:
        print(f"{name}: no row in GEO_SOURCES.md"); raise SystemExit
    if any("UNKNOWN" in l for l in rows):
        print(f"{name}: GEO_SOURCES.md row still says UNKNOWN"); raise SystemExit
    r = d.get(name)
    if not isinstance(r, dict):
        print(f"{name}: not described"); raise SystemExit
    path = os.path.join(sys.argv[2], name)
    try:
        raw = open(path, "rb").read(); feats = len(json.loads(raw)["features"])
    except (OSError, ValueError, KeyError):
        print(f"{name}: shipped file missing or invalid"); raise SystemExit
    if r.get("sha256") != hashlib.sha256(raw).hexdigest():
        print(f"{name}: receipt sha256 is not the shipped file's"); raise SystemExit
    if r.get("feature_count") != feats or (want and feats != want):
        print(f"{name}: feature count {feats} (receipt {r.get('feature_count')}, need {want or 'a match'})"); raise SystemExit
    # pinned = a git source at a 40-hex commit, OR an official download pinned by the sha256 of its artifact (checked below)
    pinned_git = re.fullmatch(r"[0-9a-f]{40}", str(r.get("source_commit") or "")) is not None
    pinned_artifact = re.fullmatch(r"[0-9a-f]{64}", str(r.get("source_artifact_sha256") or "")) is not None
    if not r.get("source_repo") or not (pinned_git or pinned_artifact):
        print(f"{name}: no pinned source (40-hex commit or 64-hex artifact digest)"); raise SystemExit
    lic = str(r.get("licence", "")).strip().lower()
    if not lic or "unknown" in lic:
        print(f"{name}: no dataset-specific licence"); raise SystemExit
    if not str(r.get("simplification_command", "")).strip() or r.get("topology_validated") is not True:
        print(f"{name}: simplification command or topology validation missing"); raise SystemExit
    if not str(r.get("attribution", "")).strip():
        print(f"{name}: no attribution line"); raise SystemExit
    if not str(r.get("source_url", "")).startswith("https://"):
        print(f"{name}: no https source_url"); raise SystemExit
    sub = r.get("subset_of")
    if sub is not None and not (isinstance(sub, dict) and re.fullmatch(r"[0-9a-f]{64}", str(sub.get("sha256", ""))) and sub.get("artifact") and sub.get("filter")):
        print(f"{name}: subset_of must name the original artifact, its sha256 and the filter"); raise SystemExit
    named = sub["artifact"] if sub else r.get("source_artifact", "")  # a declared subset: the URL names the ORIGINAL download
    if name == "gujarat-districts.json" and "vav-tharad" not in str(r.get("vav_tharad_disclosure", "")).lower():
        print(f"{name}: no recorded Vav-Tharad disclosure (the 2025 file has 33 districts)"); raise SystemExit
    if os.path.basename(str(r.get("source_url", "")).split("?")[0]).lower() != str(named).lower():
        print(f"{name}: source_url does not name the pinned artifact {r.get('source_artifact')!r}"); raise SystemExit
    art = os.path.join(sys.argv[4], str(r.get("source_artifact", "")))
    try:
        art_hash = hashlib.sha256(open(art, "rb").read()).hexdigest()
    except OSError:
        print(f"{name}: source artifact {r.get('source_artifact')!r} is not present under web/geo-source/"); raise SystemExit
    if art_hash != r.get("source_artifact_sha256"):
        print(f"{name}: source artifact digest does not match the receipt"); raise SystemExit
    try:
        note = open(os.path.join(sys.argv[4], str(r.get("evidence_note", ""))), encoding="utf-8").read()
    except OSError:
        print(f"{name}: no evidence note"); raise SystemExit
    # districts.json (the legacy 34-district file that DRAWS Vav-Tharad) needs a HUMAN review. Every other file is an official
    # source with its vintage disclosed: a dated "Checked-by:" receipt of the automated checks is enough.
    human = re.search(r"^Reviewed-by: (?!\(pending\))\S.* \d{4}-\d{2}-\d{2}\s*$", note, re.M)
    checked = re.search(r"^Checked-by: \S.* \d{4}-\d{2}-\d{2}\s*$", note, re.M)
    if not (human or (name != "districts.json" and checked)):
        print(f"{name}: evidence note has no dated 'Reviewed-by:' (human; required for districts.json) or 'Checked-by:' line"); raise SystemExit
    if name == "districts.json" and (r.get("vav_tharad_validated") is not True or "vav-tharad" not in note.lower()):
        print("districts.json: Vav-Tharad (34th district) geometry not validated in the reviewed evidence note"); raise SystemExit
print("ok")
PY
)"
    if [ "$verdict" = ok ]; then printf 'OK      4 boundary metadata consistent with the shipped files and pinned source artifacts (evidence notes: %s)\n' "$(python3 -c "import json,sys;d=json.load(open(sys.argv[1]))['files'];print(', '.join(n+': '+('human Reviewed-by' if n=='districts.json' else 'automated Checked-by, not a human review') for n in sorted(d)))" "$geo_prov" 2>/dev/null)"; else printf 'NOT OK  4 boundary provenance: %s\n' "$verdict"; fail=1; fi
  fi
fi
perf="${PERF_JSON:-$ROOT/web/perf/latest.json}"
rev_file="${REVISION_FILE:-$ROOT/REVISION}"
head_sha="$(sed -n 1p "$rev_file" 2>/dev/null || true)"; rev_state="$(sed -n 2p "$rev_file" 2>/dev/null || true)"
if [ -z "$head_sha" ]; then printf 'NOT OK  5 performance gate: no REVISION file (%s); deploy with deploy/sync.sh\n' "$rev_file"; fail=1
elif [ "$rev_state" != clean ]; then printf 'NOT OK  5 performance gate: REVISION says the tree was %s\n' "${rev_state:-unknown}"; fail=1
elif [ ! -s "$perf" ]; then printf 'NOT OK  5 performance gate: no measurement (%s missing)\n' "$perf"; fail=1
else
  verdict="$(python3 - "$perf" "$head_sha" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    print("unreadable latest.json"); raise SystemExit
sha, head = str(d.get("git_sha", "")), sys.argv[2]
if d.get("complete") is not True:
    print(f"incomplete run ({d.get('found')} of {d.get('expected')} reports)")
elif d.get("gate") != "pass":
    print("gate is " + str(d.get("gate")))
elif not sha or sha == "unknown" or not (head.startswith(sha) or sha.startswith(head)):
    print(f"measured commit {sha} is not HEAD {head[:7]}")
else:
    print("ok")
PY
)"
  if [ "$verdict" = ok ]; then printf 'OK      5 performance gate: complete, pass, measured at HEAD\n'; else printf 'NOT OK  5 performance gate: %s\n' "$verdict"; fail=1; fi
fi
# 6 Account sign-up needs a REAL email provider AND a REAL SMS provider (phone OTP is mandatory, Plan 3 / 0032).
#   The file/stub transport is dev-only. Each channel needs a provider-CONFIRMED delivery in
#   accounts.delivery_receipt: email = a signed Mailgun `delivered` webhook (a send that returned 200 is not one,
#   nor is a test-mode event); sms = an OTP receipt. SMS has no provider yet, so 6b fails closed until one exists.
envf="${LAUNCH_ENV_FILE:-${ROOT:-/opt/realty-atlas}/platform/.env}"
transport="$(grep -E '^ATLAS_MAIL_TRANSPORT=' "$envf" 2>/dev/null | tail -1 | cut -d= -f2)"
case "${transport:-file}" in
  ""|file|stub|console) printf 'NOT OK  6 messaging: transport is "%s" (dev stub): email AND sms are both unconfirmed, so no visitor can complete OTP sign-up\n' "${transport:-file}"; fail=1 ;;
  *)
    check "6a email: provider-confirmed email delivered in the last 30 days" "accounts.delivery_receipt" \
      "select count(*) from accounts.delivery_receipt where channel='email' and event='delivered' and confirmed_at > now() - interval '30 days'" 1
    check "6b sms: provider-confirmed OTP SMS delivered in the last 30 days (phone OTP is mandatory; no SMS provider yet)" "accounts.delivery_receipt" \
      "select count(*) from accounts.delivery_receipt where channel='sms' and kind='phone_otp' and event='delivered' and confirmed_at > now() - interval '30 days'" 1 ;;
esac
# 7 Browser analytics: the consent bar and privacy page describe what the browser records, so the emitter must exist AND a real
#   browser e2e run on THIS revision must have proven it (docs/platform/ANALYTICS_COLLECTOR.md, "Launch blocker"). Fails closed: the
#   receipt is written only by the e2e spec (web/tests/e2e/analytics.spec.ts); a comment or a todo cannot satisfy it.
ae="${ANALYTICS_E2E_JSON:-$ROOT/web/perf/analytics-e2e.json}"
if [ -z "$head_sha" ] || [ "$rev_state" != clean ]; then printf 'NOT OK  7 browser analytics: no clean REVISION to tie the e2e receipt to\n'; fail=1
elif [ ! -s "$ae" ]; then printf 'NOT OK  7 browser analytics: no e2e receipt (%s missing); the emitter is not proven, so the visitor copy is a draft\n' "$ae"; fail=1
else
  verdict="$(python3 - "$ae" "$head_sha" <<'PY'
import json, sys
need = {"page_view_reaches_event_table", "search_reaches_event_table", "no_cookie_before_choice",
        "accept_sets_consent_id", "reject_deletes_id_and_events", "dnt_and_gpc_store_hourly_count_only",
        "copy_matches_browser_traffic"}
try:
    d = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    print("unreadable receipt"); raise SystemExit
sha, head = str(d.get("git_sha", "")), sys.argv[2]
passed = {c.get("name") for c in d.get("cases", []) if c.get("status") == "passed"}
if d.get("complete") is not True or d.get("gate") != "pass":
    print("receipt says gate=" + str(d.get("gate")) + ", complete=" + str(d.get("complete")))
elif need - passed:
    print("missing passed cases: " + ", ".join(sorted(need - passed)))
elif not sha or sha == "unknown" or not (head.startswith(sha) or sha.startswith(head)):
    print(f"receipt commit {sha} is not HEAD {head[:7]}")
else:
    print("ok")
PY
)"
  if [ "$verdict" = ok ]; then printf 'OK      7 browser analytics: e2e receipt complete, pass, at HEAD\n'; else printf 'NOT OK  7 browser analytics: %s\n' "$verdict"; fail=1; fi
fi
# 8 Cross-browser first-visit layout stability. Layout shift is held down by CSS geometry (reserved ad and consent space), not by a
#   render-blocking sentinel (the #page-end sentinel was reverted in a8ebd8f: it failed the mobile gate and is Chromium-only). So a
#   same-SHA Firefox AND WebKit first-visit CLS run must pass, and an errored response stream must still end in the error page.
#   Receipt written by the cross-browser e2e run; fails closed like check 7. (Same-SHA mobile Lighthouse is check 5 above.)
bs="${CROSS_BROWSER_JSON:-$ROOT/web/perf/cross-browser.json}"
if [ -z "$head_sha" ] || [ "$rev_state" != clean ]; then printf 'NOT OK  8 cross-browser layout: no clean REVISION to tie the receipt to\n'; fail=1
elif [ ! -s "$bs" ]; then printf 'NOT OK  8 cross-browser layout: no receipt (%s missing); Firefox/WebKit first-visit CLS is unproven\n' "$bs"; fail=1
else
  verdict="$(python3 - "$bs" "$head_sha" <<'PY'
import json, sys
need = {"firefox_first_visit_cls_ok", "webkit_first_visit_cls_ok", "stream_error_shows_error_page"}
try:
    d = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    print("unreadable receipt"); raise SystemExit
sha, head = str(d.get("git_sha", "")), sys.argv[2]
passed = {c.get("name") for c in d.get("cases", []) if c.get("status") == "passed"}
if d.get("complete") is not True or d.get("gate") != "pass":
    print("receipt says gate=" + str(d.get("gate")) + ", complete=" + str(d.get("complete")))
elif need - passed:
    print("missing passed cases: " + ", ".join(sorted(need - passed)))
elif not sha or sha == "unknown" or not (head.startswith(sha) or sha.startswith(head)):
    print(f"receipt commit {sha} is not HEAD {head[:7]}")
else:
    print("ok")
PY
)"
  if [ "$verdict" = ok ]; then printf 'OK      8 cross-browser layout: Firefox + WebKit first-visit CLS and stream-error page proven at HEAD\n'; else printf 'NOT OK  8 cross-browser layout: %s\n' "$verdict"; fail=1; fi
fi
if [ "${PUBLIC_LAUNCH:-false}" = true ]; then echo "NOTE    PUBLIC_LAUNCH is already true in this shell"; fi
if [ "$fail" = 0 ]; then echo "READY"; else echo "NOT READY"; fi
exit "$fail"
