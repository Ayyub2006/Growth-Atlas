#!/usr/bin/env bash
# Tests for oneshot_release.sh, safe to run at any time. Nothing reaches the host: the window and lock cases stop before
# any copy, and the gate cases use ATLAS_DRY_DEPLOY=1 (stubbed sync.sh and ssh) in a scratch base dir with a scratch lock.
# Run: bash deploy/test_oneshot_release.sh
set -u; S="$(cd "$(dirname "$0")" && pwd)/oneshot_release.sh"; fail=0
pass() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
TMP="$(mktemp -d)"; export ATLAS_LOCK="$TMP/lock"
TGT="$(git -C "$(dirname "$S")" rev-parse HEAD)"

h=$(date -u +%H)
if [ "$h" -ge 14 ] && [ "$h" -lt 23 ]; then
  out=$(ATLAS_BASE="$TMP/w" bash "$S" "$TGT" 082fed1 2>&1); rc=$?
  [ $rc -eq 2 ] && echo "$out" | grep -q REFUSED && pass "refuses inside the window" || bad "refuse: rc=$rc $out"
  out=$(ATLAS_BASE="$TMP/w" ATLAS_TEST_IGNORE_WINDOW=1 bash "$S" "$TGT" 082fed1 2>&1); rc=$?
  [ $rc -eq 2 ] && pass "window bypass is ignored without dry-deploy" || bad "window bypass without dry: rc=$rc"
else echo "SKIP window tests (outside 14-23 UTC)"; fi

( exec 9>"$ATLAS_LOCK"; flock 9; sleep 4 ) & sleep 1
ATLAS_BASE="$TMP/w" bash "$S" "$TGT" 082fed1 >/dev/null 2>&1; rc=$?
[ $rc -eq 3 ] && pass "lock blocks a second run" || bad "lock: rc=$rc"; wait

# a malformed (truncated) rollback SHA is refused BEFORE anything is copied (receipt 20261128T135335Z: 38 hex chars passed silently)
out=$(ATLAS_BASE="$TMP/badrb" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true bash "$S" "$TGT" "${TGT:2:38}" 2>&1); rc=$?
[ $rc -eq 2 ] && echo "$out" | grep -q "ROLLBACK '.*' is not a commit" && ! ls "$TMP"/badrb/receipts/*.log >/dev/null 2>&1 \
  && pass "a malformed rollback SHA is refused before any deploy" || bad "malformed rollback: rc=$rc $out"

dry() { ATLAS_BASE="$TMP/$1" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD="$2" bash "$S" "$TGT" 082fed1 >/dev/null 2>&1; }
dry red "false"; rc=$?; r=$(cat "$TMP"/red/receipts/*.txt)
[ $rc -eq 4 ] && echo "$r" | grep -q "RELEASE GATE FAILED: live suite red" && echo "$r" | grep -q "END state=gate_failed" \
  && pass "red suite after CANARY OK fails the release (exit 4)" || bad "red suite: rc=$rc"
dry green "true"; rc=$?
[ $rc -eq 0 ] && grep -q "END state=deployed" "$TMP"/green/receipts/*.txt && pass "green suite on target exits 0" || bad "green: rc=$rc"
dry pinned "git rev-parse HEAD"; grep -qx "$TGT" "$TMP"/pinned/receipts/*.log && pass "suite runs inside the target checkout ($TGT)" || bad "suite not on target"

# ---- fast gate (Nash 2026-11-29): refusals and the narrowed-scope receipt -------------------------------------------------------------------
fastrun() { ATLAS_BASE="$TMP/$1" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_GATE=fast ATLAS_FAST_GREP="${GREP-portal}" ATLAS_FAST_REASON="${REASON-css only}" ATLAS_SUITE_CMD=true ATLAS_DRY_SMOKE="${SMOKE:-ok}" bash "$S" "$TGT" "${RB:-$TGT}" 2>&1; }
out=$(REASON="" fastrun fast_noreason); rc=$?; [ $rc -eq 2 ] && echo "$out" | grep -q "no ATLAS_FAST_REASON" && pass "fast gate refused without a reason" || bad "fast noreason: rc=$rc $out"
out=$(GREP="" fastrun fast_nogrep); rc=$?; [ $rc -eq 2 ] && echo "$out" | grep -q "no ATLAS_FAST_GREP" && pass "fast gate refused without focused tests" || bad "fast nogrep: rc=$rc"
out=$(RB=082fed1 fastrun fast_material); rc=$?; [ $rc -eq 2 ] && echo "$out" | grep -qE "material paths changed|files changed" && pass "fast gate refused when material paths changed between rollback and target" || bad "fast material: rc=$rc $(echo "$out" | tail -2)"
fastrun fast_ok >/dev/null; rc=$?; r=$(cat "$TMP"/fast_ok/receipts/*.txt)
[ $rc -eq 0 ] && echo "$r" | grep -q "GATE=fast reason='css only'" && echo "$r" | grep -q "LIVE SMOKE ok" && echo "$r" | grep -q "END state=deployed (gate=fast" \
  && pass "fast gate (no material change): focused tests + smoke, receipt states gate=fast and the reason" || bad "fast ok: rc=$rc"
SMOKE=fail fastrun fast_smoke >/dev/null; rc=$?; r=$(cat "$TMP"/fast_smoke/receipts/*.txt)
[ $rc -eq 4 ] && echo "$r" | grep -q "RELEASE GATE FAILED: live smoke" && pass "a failing live smoke fails the fast gate (exit 4)" || bad "fast smoke: rc=$rc"
mkdir -p "$TMP/fast_due/receipts"; for i in 1 2 3 4 5; do printf 'GATE=fast\nEND state=deployed (gate=fast)\n' > "$TMP/fast_due/receipts/release-2026010${i}T000000Z.txt"; done
out=$(fastrun fast_due); rc=$?; [ $rc -eq 2 ] && echo "$out" | grep -q "a full gate is due" && pass "after 5 fast releases a full gate is due (fast refused)" || bad "fast due: rc=$rc $(echo "$out" | tail -1)"
out=$(ATLAS_BASE="$TMP/full_default" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true bash "$S" "$TGT" "$TGT" 2>&1); grep -q "GATE=full" "$TMP"/full_default/receipts/*.txt && pass "default gate stays FULL" || bad "default gate not full"

dryc() { ATLAS_BASE="$TMP/$1" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true ATLAS_DRY_CANARY="$2" bash "$S" "$TGT" 082fed1 >/dev/null 2>&1; }
dryc rb fail; rc=$?
[ $rc -eq 1 ] && grep -q "END state=rolled_back" "$TMP"/rb/receipts/*.txt && ! grep -q "LIVE SUITE" "$TMP"/rb/receipts/*.txt \
  && pass "target canary failure rolls back (exit 1, no suite)" || bad "rollback path: rc=$rc"
dryc br fail_all; rc=$?
[ $rc -eq 1 ] && grep -q "END state=broken" "$TMP"/br/receipts/*.txt && pass "rollback canary failure reports broken" || bad "broken path: rc=$rc"
ATLAS_BASE="$TMP/stale" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true ATLAS_DRY_RUNREV=deadbeef bash "$S" "$TGT" 082fed1 >/dev/null 2>&1; rc=$?
[ $rc -eq 1 ] && grep -q "built from 'deadbeef'" "$TMP"/stale/receipts/*.txt && grep -q "END state=rolled_back" "$TMP"/stale/receipts/*.txt \
  && pass "CANARY OK on a stale running build rolls back, not deployed" || bad "stale build: rc=$rc"
ATLAS_BASE="$TMP/req" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true ATLAS_REQUIRE_LIVE=dde68cf ATLAS_DRY_LIVE=082fed1 bash "$S" "$TGT" dde68cf >/dev/null 2>&1; rc=$?
[ $rc -eq 2 ] && grep -q "REFUSED: live web is 082fed1, release requires dde68cf" "$TMP"/req/receipts/*.txt && ! grep -q "DEPLOYED" "$TMP"/req/receipts/*.txt \
  && pass "chained release refuses unless the previous release is live" || bad "require-live: rc=$rc"
mkdir -p "$TMP/req2/receipts"; printf "x START target=dde68cf rollback=0\nx END state=deployed\n" > "$TMP/req2/receipts/release-20261126T230500Z.txt"; ATLAS_BASE="$TMP/req2" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true ATLAS_REQUIRE_LIVE=dde68cf ATLAS_DRY_LIVE=dde68cf bash "$S" "$TGT" dde68cf >/dev/null 2>&1; rc=$?
[ $rc -eq 0 ] && pass "chained release proceeds when the previous release is live" || bad "require-live ok: rc=$rc"
chain() {  # $1 dir, $2 release-1 END state (or "none" for no receipt), $3 host STATUS text
  mkdir -p "$TMP/$1/receipts"
  [ "$2" != none ] && printf 'x START target=dde68cfaaaa rollback=082\nx END state=%s (full log)\n' "$2" > "$TMP/$1/receipts/release-20261126T230500Z.txt"
  ATLAS_BASE="$TMP/$1" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD=true ATLAS_REQUIRE_LIVE=dde68cfaaaa ATLAS_DRY_LIVE=dde68cfaaaa ATLAS_DRY_STATUS="$3" bash "$S" "$TGT" dde68cf >/dev/null 2>&1
}
chain c1 gate_failed none; rc=$?
[ $rc -eq 2 ] && grep -q "REFUSED: previous release dde68cfaaaa did not end deployed" "$TMP"/c1/receipts/release-2*Z.txt 2>/dev/null || grep -q "REFUSED: previous release" "$TMP"/c1/receipts/*.txt
[ $rc -eq 2 ] && pass "chain refuses when release 1 is running but its live suite failed (gate_failed)" || bad "gate_failed chain: rc=$rc"
chain c2 none none; rc=$?
[ $rc -eq 2 ] && pass "chain refuses when release 1 left no receipt" || bad "no receipt: rc=$rc"
chain c3 deployed "DEPLOYED x but the live browser suite failed"; rc=$?
[ $rc -eq 2 ] && pass "chain refuses while the host carries a REVISION.STATUS note" || bad "status note: rc=$rc"
chain c4 deployed none; rc=$?
[ $rc -eq 0 ] && pass "chain proceeds: release 1 deployed, suite green, no status note, running SHA matches" || bad "chain ok: rc=$rc"
mkdir -p "$TMP/ov/suite-overlay/$TGT"; echo "OVERLAID" > "$TMP/ov/suite-overlay/$TGT/visitor-matrix.spec.ts"
ATLAS_BASE="$TMP/ov" ATLAS_DRY_DEPLOY=1 ATLAS_TEST_IGNORE_WINDOW=1 ATLAS_SUITE_CMD="cat tests/e2e/visitor-matrix.spec.ts" bash "$S" "$TGT" 082fed1 >/dev/null 2>&1; rc=$?
[ $rc -eq 0 ] && grep -qx "OVERLAID" "$TMP"/ov/receipts/*.log && grep -q "SUITE OVERLAY visitor-matrix.spec.ts sha256" "$TMP"/ov/receipts/*.txt \
  && pass "test-only suite overlay for the target is applied before the live suite and recorded" || bad "suite overlay: rc=$rc"
for d in "$TMP"/*/target "$TMP"/*/rollback; do git -C "$(dirname "$S")" worktree remove --force "$d" 2>/dev/null; done
git -C "$(dirname "$S")" worktree prune; rm -rf "$TMP"; exit $fail
