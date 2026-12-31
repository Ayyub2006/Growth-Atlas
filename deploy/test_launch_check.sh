#!/usr/bin/env bash
# Both failure paths of the launch check, plus a positive control. Runs without Docker (LAUNCH_SKIP_DB=1).
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
printf "abc1234def\nclean\n" > "$T/rev_ok"; printf "abc1234def\ndirty\n" > "$T/rev_dirty"
mkdir -p "$T/geo"
python3 - "$T/geo" <<'PY'
import hashlib, json, sys
g = sys.argv[1]
def put(name, n):
    raw = json.dumps({"features": [{"properties": {"i": i}} for i in range(n)]}).encode()
    open(f"{g}/{name}", "wb").write(raw); return hashlib.sha256(raw).hexdigest()
import os
os.makedirs(f"{g}/source", exist_ok=True)
open(f"{g}/source/src.zip", "wb").write(b"source bytes")
SRC = hashlib.sha256(b"source bytes").hexdigest()
open(f"{g}/source/note_ok.md", "w").write("Vav-Tharad checked against the district notification.\nReviewed-by: A. Reviewer 2026-11-25\n")
open(f"{g}/source/note_unsigned.md", "w").write("Vav-Tharad checked against the district notification.\n")
open(f"{g}/source/note_novav.md", "w").write("Boundaries look fine.\nReviewed-by: A. Reviewer 2026-11-25\n")
base = {"source_repo": "example/maps", "source_commit": "a" * 40, "licence": "CC BY 2.5 India", "simplification_command": "mapshaper -simplify 5%", "topology_validated": True,
        "source_url": "https://example.org/maps.zip", "source_artifact": "src.zip", "source_artifact_sha256": SRC, "evidence_note": "note_ok.md"}
def receipt(f, **over):
    d = {"files": {"states.json": {**base, "sha256": put("states.json", 36), "feature_count": 36},
                   "districts.json": {**base, "sha256": put("districts.json", 34), "feature_count": 34, "vav_tharad_validated": True, "vav_tharad_source": "named source"}}}
    for k, v in over.items(): f_, key = k.split("__"); d["files"][f_ + ".json"][key] = v
    json.dump(d, open(f"{g}/{f}", "w"))
receipt("prov_ok.json")
receipt("prov_badsha.json", districts__sha256="0" * 64)
receipt("prov_nocommit.json", states__source_commit="main")
receipt("prov_novav.json", districts__vav_tharad_validated=False)
receipt("prov_badartifact.json", states__source_artifact_sha256="0" * 64)
receipt("prov_noartifact.json", states__source_artifact="missing.zip")
receipt("prov_unsigned.json", states__evidence_note="note_unsigned.md")
receipt("prov_novavnote.json", districts__evidence_note="note_novav.md")
receipt("prov_count.json", districts__feature_count=33)
receipt("prov_unknownlic.json", states__licence="unknown")
PY
run() { LAUNCH_SKIP_DB=1 GEO_DIR="$T/geo" GEO_PROVENANCE_JSON="${GP:-$T/geo/prov_ok.json}" ANALYTICS_E2E_JSON="${AE:-$T/none_ae.json}" CROSS_BROWSER_JSON="${CB:-$T/none_cb.json}" GEO_FILE="$1" PERF_JSON="$2" REVISION_FILE="${REV:-$T/rev_ok}" "$D/launch_check.sh"; }
ok=0
echo "UNKNOWN provenance" > "$T/geo_bad.md"; echo "source verified: pinned SHA" > "$T/geo_ok.md"
echo '{"complete":true,"gate":"pass","git_sha":"abc1234"}' > "$T/perf_ok.json"
echo '{"complete":false,"found":29,"expected":30,"gate":"fail","git_sha":"abc1234"}' > "$T/perf_incomplete.json"
echo '{"complete":true,"gate":"pass","git_sha":"0000000"}' > "$T/perf_stale.json"
expect_fail() { local name="$1" want="$2"; shift 2; out="$("$@")"; if [ $? -ne 0 ] && printf '%s' "$out" | grep -q "$want"; then echo "PASS  $name"; else echo "FAIL  $name"; echo "$out" | sed 's/^/      /'; ok=1; fi; }
expect_fail "GEO_SOURCES containing UNKNOWN fails" "boundary provenance: GEO_SOURCES.md still says UNKNOWN" run "$T/geo_bad.md" "$T/perf_ok.json"
expect_fail "an incomplete run fails" "incomplete run (29 of 30" run "$T/geo_ok.md" "$T/perf_incomplete.json"
expect_fail "a measurement at another commit fails" "is not HEAD" run "$T/geo_ok.md" "$T/perf_stale.json"
REV="$T/missing" expect_fail "a missing REVISION fails" "no REVISION file" run "$T/geo_ok.md" "$T/perf_ok.json"
REV="$T/rev_dirty" expect_fail "a dirty REVISION fails" "tree was dirty" run "$T/geo_ok.md" "$T/perf_ok.json"
expect_fail "no measurement fails" "no measurement" run "$T/geo_ok.md" "$T/none.json"
out="$(run "$T/geo_ok.md" "$T/perf_ok.json")"
if printf '%s' "$out" | grep -q "OK      5 performance gate" && printf '%s' "$out" | grep -q "OK      4 boundary"; then echo "PASS  complete, pass, HEAD and verified geo metadata (consistency, not truth) is accepted by checks 4 and 5"; else echo "FAIL  positive control"; echo "$out"; ok=1; fi
# check 4 receipt: removing the word UNKNOWN is not provenance
GP="$T/none_prov.json" expect_fail "no geo receipt fails" "4 boundary provenance: no machine-readable receipt" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_badsha.json" expect_fail "a receipt for other bytes fails" "districts.json: receipt sha256 is not the shipped file" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_nocommit.json" expect_fail "an unpinned source commit fails" "no pinned source repo and 40-hex commit" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_novav.json" expect_fail "an unvalidated Vav-Tharad fails" "Vav-Tharad (34th district) geometry not validated in the reviewed evidence note" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_count.json" expect_fail "a district count other than 34 fails" "districts.json: feature count 34 (receipt 33" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_unknownlic.json" expect_fail "an unknown licence fails" "no dataset-specific licence" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_badartifact.json" expect_fail "a source artifact digest mismatch fails" "source artifact digest does not match" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_noartifact.json" expect_fail "a missing source artifact fails" "is not present under source/" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_unsigned.json" expect_fail "an evidence note without a reviewer fails" "no 'Reviewed-by" run "$T/geo_ok.md" "$T/perf_ok.json"
GP="$T/geo/prov_novavnote.json" expect_fail "a districts note that never mentions Vav-Tharad fails" "not validated in the reviewed evidence note" run "$T/geo_ok.md" "$T/perf_ok.json"
# check 7: browser analytics receipt (fails closed; the positive control proves it can pass)
python3 - "$T" <<'PY'
import json, sys
names = ["page_view_reaches_event_table", "search_reaches_event_table", "no_cookie_before_choice", "accept_sets_consent_id",
         "reject_deletes_id_and_events", "dnt_and_gpc_store_hourly_count_only", "copy_matches_browser_traffic"]
def w(f, sha="abc1234", cases=names, gate="pass", complete=True):
    json.dump({"complete": complete, "gate": gate, "git_sha": sha, "cases": [{"name": n, "status": "passed"} for n in cases]}, open(sys.argv[1] + "/" + f, "w"))
w("ae_ok.json"); w("ae_stale.json", sha="0000000"); w("ae_partial.json", cases=names[:-1]); w("ae_fail.json", gate="fail")
PY
expect_fail "no analytics receipt fails" "7 browser analytics: no e2e receipt" run "$T/geo_ok.md" "$T/perf_ok.json"
AE="$T/ae_stale.json" expect_fail "a receipt at another commit fails" "7 browser analytics: receipt commit" run "$T/geo_ok.md" "$T/perf_ok.json"
AE="$T/ae_partial.json" expect_fail "a receipt missing a case fails" "missing passed cases: copy_matches_browser_traffic" run "$T/geo_ok.md" "$T/perf_ok.json"
AE="$T/ae_fail.json" expect_fail "a failed receipt fails" "gate=fail" run "$T/geo_ok.md" "$T/perf_ok.json"
out="$(AE="$T/ae_ok.json" run "$T/geo_ok.md" "$T/perf_ok.json")"
if printf '%s' "$out" | grep -q "OK      7 browser analytics"; then echo "PASS  a complete receipt at HEAD is accepted by check 7"; else echo "FAIL  check 7 positive control"; echo "$out"; ok=1; fi
# check 8: Firefox/WebKit first-visit CLS + stream-error page (CSS geometry carries CLS; the #page-end sentinel is gone)
python3 - "$T" <<'PY'
import json, sys
names = ["firefox_first_visit_cls_ok", "webkit_first_visit_cls_ok", "stream_error_shows_error_page"]
def w(f, sha="abc1234", cases=names, gate="pass"):
    json.dump({"complete": True, "gate": gate, "git_sha": sha, "cases": [{"name": n, "status": "passed"} for n in cases]}, open(sys.argv[1] + "/" + f, "w"))
w("cb_ok.json"); w("cb_stale.json", sha="0000000"); w("cb_partial.json", cases=names[:-1]); w("cb_nowebkit.json", cases=[names[0], names[2]])
PY
expect_fail "no cross-browser receipt fails" "8 cross-browser layout: no receipt" run "$T/geo_ok.md" "$T/perf_ok.json"
CB="$T/cb_stale.json" expect_fail "a receipt at another commit fails" "8 cross-browser layout: receipt commit" run "$T/geo_ok.md" "$T/perf_ok.json"
CB="$T/cb_nowebkit.json" expect_fail "a receipt without WebKit fails" "missing passed cases: webkit_first_visit_cls_ok" run "$T/geo_ok.md" "$T/perf_ok.json"
CB="$T/cb_partial.json" expect_fail "a receipt without the stream-error case fails" "missing passed cases: stream_error_shows_error_page" run "$T/geo_ok.md" "$T/perf_ok.json"
out="$(CB="$T/cb_ok.json" run "$T/geo_ok.md" "$T/perf_ok.json")"
if printf '%s' "$out" | grep -q "OK      8 cross-browser layout"; then echo "PASS  a complete same-SHA receipt is accepted by check 8"; else echo "FAIL  check 8 positive control"; echo "$out"; ok=1; fi
exit $ok
