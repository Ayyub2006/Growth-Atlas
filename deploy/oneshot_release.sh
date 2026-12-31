#!/usr/bin/env bash
# One-shot Atlas release (growthatlas.in on ucrscraper only; nothing else on this VPS is touched).
#   oneshot_release.sh <target-sha> <rollback-sha>
# Deploys <target-sha> from a fresh detached checkout (never the active worktree) with that checkout's own deploy/sync.sh,
# requires CANARY OK, rolls back to <rollback-sha> from its own fresh checkout if the canary fails, then runs the full live
# suite and writes a receipt. The 14:00-23:00 UTC agent-window guard stays in sync.sh/deploy.sh; this refuses too.
# Exit: 0 deployed AND live suite green on the target SHA; 1 canary failed (rolled back, or broken); 2 refused (window);
#       3 another release holds the lock; 4 deployed but the release gate failed (live suite red, or suite not on target).
# Suite policy: a red suite after CANARY OK does NOT roll back (the site answered healthy); it fails the release loudly in the
# receipt, the exit status and the host REVISION.STATUS. Only a canary failure rolls back.
# Test hooks (deploy/test_oneshot_release.sh): ATLAS_DRY_DEPLOY=1 replaces sync.sh and every ssh call with stubs, so nothing
# reaches the host; only then may ATLAS_TEST_IGNORE_WINDOW=1 skip the window refusal. ATLAS_SUITE_CMD overrides the suite.
# ATLAS_DRY_CANARY=fail (target canary fails) | fail_all (rollback canary fails too) exercises the rollback/broken paths.
# A sync.sh refusal (rc 2, REFUSING: window, disk) changes nothing on the host: state=refused, exit 2, no rollback.
set -uo pipefail
TARGET="${1:?target sha}"; ROLLBACK="${2:?rollback sha}"
REPO="${ATLAS_REPO:-/root/wt-release}"                # git objects only; its working tree is never used
DEPS="${ATLAS_DEPS_DIR:-/root/wt-release/web}"         # node_modules + the untracked .pw-live.config.ts are borrowed from here
DRY="${ATLAS_DRY_DEPLOY:-0}"
# The public live suite every release today ran (100-137 tests, ~6 min). The other specs need the local DB/compose stack.
LIVE_SPECS="tests/e2e/visitor-matrix.spec.ts tests/e2e/first-screen.spec.ts tests/e2e/privacy-browser.spec.ts tests/e2e/budget-lens-board.spec.ts tests/e2e/perf-boards.spec.ts tests/e2e/tiles-and-status.spec.ts tests/e2e/credits.spec.ts"
BASE="${ATLAS_BASE:-/root/atlas-release}"; mkdir -p "$BASE/receipts"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"; R="$BASE/receipts/release-$STAMP.txt"; L="$BASE/receipts/release-$STAMP.log"
note() { echo "$(date -u +%FT%TZ) $*" | tee -a "$R"; }
host() { if [ "$DRY" = 1 ]; then echo "dry-host"; else ssh -o BatchMode=yes -o ConnectTimeout=20 ucrscraper "$@"; fi; }

exec 9>"${ATLAS_LOCK:-/run/lock/atlas-release.lock}"
flock -n 9 || { echo "another Atlas release holds the lock" >&2; exit 3; }
h="$(date -u +%H)"
if [ "$h" -ge 14 ] && [ "$h" -lt 23 ] && ! { [ "$DRY" = 1 ] && [ "${ATLAS_TEST_IGNORE_WINDOW:-0}" = 1 ]; }; then note "REFUSED: inside the 14:00-23:00 UTC agent window; nothing copied"; exit 2; fi
note "START target=$TARGET rollback=$ROLLBACK overrides: $(env | grep -oE '^ATLAS_[A-Z_]+=[^ ]*' | paste -sd' ' || true)"
# Preflight (before anything is copied): both commits must exist in $REPO; the rollback is normalised to its full SHA, so a truncated or
# mistyped SHA is refused here instead of failing later, inside a rollback, when it is needed (receipt 20261128T135335Z, 38-char SHA).
for _v in TARGET ROLLBACK; do
  _x="${!_v}"; _full="$(git -C "$REPO" rev-parse --verify -q "$_x^{commit}" 2>/dev/null)" || _full=""
  if ! [[ "$_full" =~ ^[0-9a-f]{40}$ ]]; then note "REFUSED: $_v '$_x' is not a commit in $REPO; nothing copied"; note "END state=refused"; exit 2; fi
  printf -v "$_v" '%s' "$_full"
done

# Gate mode (Nash 2026-11-29: do not run the ~20 min full live suite for every small event). Default stays FULL.
# ATLAS_GATE=fast = build/type-checked source + CANARY + focused live browser tests (ATLAS_FAST_GREP) + live smoke. Refused unless ALL hold:
#   a stated reason (ATLAS_FAST_REASON); no material path changed between rollback and target (migrations, deploy/, dependencies, framework
#   config, Dockerfile/compose, the API, auth/payment/checkout/webhook/token/upload/admin code); at most ATLAS_MAX_FILES (60) files changed;
#   fewer than ATLAS_MAX_FAST (5) fast releases since the last FULL-gate release; a focused test pattern is given.
GATE="${ATLAS_GATE:-full}"
if [ "$GATE" = fast ]; then
  fast_refuse() { note "REFUSED: fast gate not allowed: $1; use the full gate (nothing copied)"; note "END state=refused"; exit 2; }
  [ -n "${ATLAS_FAST_REASON:-}" ] || fast_refuse "no ATLAS_FAST_REASON"
  [ -n "${ATLAS_FAST_GREP:-}" ] || fast_refuse "no ATLAS_FAST_GREP (the focused tests to run)"
  changed="$(git -C "$REPO" diff --name-only "$ROLLBACK" "$TARGET" 2>/dev/null)"
  material="$(printf '%s\n' "$changed" | grep -E '^(platform/migrations/|deploy/|web/package(-lock)?\.json|web/next\.config|web/Dockerfile|Dockerfile|docker-compose|platform/pyproject|platform/src/atlas_platform/api/|web/app/api/|web/middleware)|(auth|payment|checkout|webhook|token|upload|admin)[^/]*\.(ts|tsx|py|php|sql)$' | head -5 | paste -sd' ')"
  [ -z "$material" ] || fast_refuse "material paths changed ($material)"
  nfiles="$(printf '%s\n' "$changed" | grep -c .)"; [ "$nfiles" -le "${ATLAS_MAX_FILES:-60}" ] || fast_refuse "$nfiles files changed (max ${ATLAS_MAX_FILES:-60})"
  nfast=0
  for _r in $(ls -t "$BASE"/receipts/release-*.txt 2>/dev/null | grep -v "$R"); do
    grep -q "END state=deployed" "$_r" || continue
    if grep -q "GATE=fast" "$_r"; then nfast=$((nfast + 1)); else break; fi
  done
  [ "$nfast" -lt "${ATLAS_MAX_FAST:-5}" ] || fast_refuse "$nfast fast releases since the last full-gate release (max ${ATLAS_MAX_FAST:-5}): a full gate is due"
  note "GATE=fast reason='${ATLAS_FAST_REASON}' files_changed=$nfiles fast_since_last_full=$nfast focused='${ATLAS_FAST_GREP}'"
else
  note "GATE=full"
fi
MINPASS="${ATLAS_MIN_PASS:-$([ "$GATE" = fast ] && echo 5 || echo 100)}"
smoke() {  # live smoke: every URL answers 200 on the deployed site (fast gate only)
  local u c bad=0
  [ "$DRY" = 1 ] && { [ "${ATLAS_DRY_SMOKE:-ok}" = fail ] && { note "SMOKE FAIL (dry)"; return 1; }; return 0; }
  for u in ${ATLAS_SMOKE_URLS:-/ /gujarat /gujarat/ahmedabad /datasets/city-listings /datasets/gujarat-listings /api/v1/datasets /sitemap.xml}; do
    c="$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "${ATLAS_SMOKE_BASE:-https://growthatlas.in}$u")"
    [ "$c" = 200 ] || { note "SMOKE FAIL $u -> $c"; bad=1; }
  done
  return $bad
}

checkout() {  # fresh detached checkout of commit $1 at $2
  git -C "$REPO" worktree remove --force "$2" >>"$L" 2>&1; rm -rf "$2"; git -C "$REPO" worktree prune
  git -C "$REPO" worktree add --detach "$2" "$1" >>"$L" 2>&1
}
deploy_from() {  # $1 = checkout dir. Returns 0 = sync.sh exit 0 with "CANARY OK" as its LAST line; 2 = sync.sh refused
                 # (nothing copied/built); 1 = anything else.
  local out rc ok; out="$(mktemp)"
  if [ "$DRY" = 1 ]; then
    local which; which="$(basename "$1")"
    case "${ATLAS_DRY_CANARY:-ok}:$which" in fail:target|fail_all:*) printf 'dry sync %s\nCANARY FAILED\n' "$which" >"$out" ;; *) printf 'dry sync %s\nCANARY OK\n' "$which" >"$out" ;; esac
  else (cd "$1" && timeout 3000 deploy/sync.sh) >"$out" 2>&1; fi; rc=$?; LASTDIR="$1"
  cat "$out" >>"$L"; tail -1 "$out" | grep -q "CANARY OK"; ok=$?
  if [ $rc -eq 2 ] && grep -q "REFUSING" "$out"; then rm -f "$out"; return 2; fi
  rm -f "$out"; [ $rc -eq 0 ] && [ $ok -eq 0 ] || return 1
  local want have; want="$(git -C "$1" rev-parse HEAD)"; have="$(runrev)"
  [ "$want" = "$have" ] && return 0
  note "CANARY OK but the running web container was built from '${have:-unknown}', not $want"; return 1
}
settle() {  # after a failed sync: if the remote deploy.sh is still running (ssh dropped mid-build), wait for it, then let the
            # host's own canary decide, so a rollback never races a build that is still in progress. 0 = target is healthy.
  [ "$DRY" = 1 ] && return 1
  local i rc want; want="$(git -C "$REPO" rev-parse "$TARGET")"
  for i in $(seq 1 60); do host 'pgrep -f "[d]eploy/deploy.sh" >/dev/null'; rc=$?; [ $rc -eq 1 ] && break; sleep 30; done  # 255 = ssh blip: retry
  [ "$(runrev)" = "$want" ] || return 1   # REVISION on disk is rsynced BEFORE the build, so only the running container counts
  host 'cd /opt/realty-atlas && ./deploy/canary.sh 2>&1 | tail -1' 2>/dev/null | grep -q "CANARY OK" || return 1
  host 'rm -f /opt/realty-atlas/REVISION.STATUS'
}
LASTDIR=""
runrev() {  # the commit the running web container was BUILT from (compose sets REVISION in its env); the only proof of what is live
  if [ "$DRY" = 1 ]; then
    if [ -n "${ATLAS_DRY_RUNREV:-}" ] && [ "$(basename "$LASTDIR")" = target ]; then echo "$ATLAS_DRY_RUNREV"; else git -C "$LASTDIR" rev-parse HEAD; fi
  else host 'docker inspect -f "{{range .Config.Env}}{{println .}}{{end}}" realty-atlas-web-1' 2>/dev/null | sed -n 's/^REVISION=//p'; fi
}
running() { host 'docker inspect -f "{{.State.StartedAt}}" realty-atlas-web-1' 2>&1; }

note "live web container before: $(running)"
# The rollback must be what is running now (a rollback target that is not the live revision is not a rollback) unless explicitly overridden.
if [ "$DRY" != 1 ] && [ "${ATLAS_ROLLBACK_NOT_LIVE:-0}" != 1 ] && [ "$(runrev)" != "$ROLLBACK" ]; then
  note "REFUSED: rollback $ROLLBACK is not the live revision '$(runrev)'; nothing copied"; note "END state=refused"; exit 2
fi
# Chained release: ATLAS_REQUIRE_LIVE=<sha> deploys only if the running web container was built from that commit (i.e. the
# previous release really went live). Anything else (it failed, rolled back, or someone deployed by hand) changes nothing.
if [ -n "${ATLAS_REQUIRE_LIVE:-}" ]; then
  if [ "$DRY" = 1 ]; then live="${ATLAS_DRY_LIVE:-}"; else live="$(host 'docker inspect -f "{{range .Config.Env}}{{println .}}{{end}}" realty-atlas-web-1' 2>/dev/null | sed -n 's/^REVISION=//p')"; fi
  case "$live" in "$ATLAS_REQUIRE_LIVE"*) ;;
    *) note "REFUSED: live web is ${live:-unknown}, release requires $ATLAS_REQUIRE_LIVE (nothing copied)"; note "END state=refused"; exit 2 ;; esac
  # Running is not enough: the previous release must have PASSED its own gate (its live suite). Its newest receipt (same base
  # dir) must end "state=deployed", and the host must carry no REVISION.STATUS note (staged / suite failed / rolled back).
  prev="$(grep -l "START target=$ATLAS_REQUIRE_LIVE" "$BASE"/receipts/release-*.txt 2>/dev/null | grep -v "$R" | sort | tail -1)"
  if [ -z "$prev" ] || ! grep -q "END state=deployed" "$prev"; then
    note "REFUSED: previous release $ATLAS_REQUIRE_LIVE did not end deployed (receipt: ${prev:-none}; $(grep -o 'END state=[a-z_]*' "$prev" 2>/dev/null || echo no END line)). Nothing copied"; note "END state=refused"; exit 2
  fi
  if [ "$DRY" = 1 ]; then st="${ATLAS_DRY_STATUS:-none}"; else st="$(host 'cat /opt/realty-atlas/REVISION.STATUS 2>/dev/null || echo none')"; fi
  if [ "$st" != none ]; then note "REFUSED: host REVISION.STATUS says: $st. Nothing copied"; note "END state=refused"; exit 2; fi
  note "precondition ok: live web is ${live:0:12}, its release receipt ended deployed ($prev), no host status note"
fi
T="$BASE/target"
if ! checkout "$TARGET" "$T"; then note "FAIL: could not check out $TARGET; live site untouched"; exit 1; fi
deploy_from "$T"; d=$?
if [ $d -eq 0 ]; then
  note "DEPLOYED $TARGET: CANARY OK"; state=deployed
elif [ $d -eq 2 ]; then
  note "REFUSED by sync.sh or deploy.sh (nothing built; source may be staged, see the host REVISION.STATUS and log). No rollback needed"; state=refused
elif settle; then
  note "sync.sh failed, but the host finished building $TARGET and its own canary says CANARY OK"; state=deployed
else
  note "CANARY FAILED for $TARGET; rolling back to $ROLLBACK"
  B="$BASE/rollback"
  if checkout "$ROLLBACK" "$B" && deploy_from "$B"; then
    host "printf 'ROLLED BACK to %s at %s: canary failed for %s (receipt %s on the deploy host).\n' '$ROLLBACK' \"\$(date -u +%FT%TZ)\" '$TARGET' '$R' > /opt/realty-atlas/REVISION.STATUS"
    note "ROLLED BACK to $ROLLBACK: CANARY OK"; state=rolled_back
  else
    host "printf 'BROKEN at %s: canary failed for %s AND for the rollback %s. Needs a human (receipt %s on the deploy host).\n' \"\$(date -u +%FT%TZ)\" '$TARGET' '$ROLLBACK' '$R' > /opt/realty-atlas/REVISION.STATUS"
    note "ROLLBACK CANARY FAILED: the site needs a human now"; state=broken
  fi
fi
note "host REVISION: $(host 'head -1 /opt/realty-atlas/REVISION' 2>&1)"
note "host REVISION.STATUS: $(host 'cat /opt/realty-atlas/REVISION.STATUS 2>/dev/null || echo none')"
note "live web container after: $(running)"

if [ "$state" = deployed ]; then
  # The suite runs from the TARGET checkout itself (its tests are the target's tests); only node_modules and the untracked
  # live config are borrowed. A suite tree that is not the target SHA fails the gate; it is never just a warning.
  want="$(git -C "$REPO" rev-parse "$TARGET")"; have="$(git -C "$T" rev-parse HEAD)"
  ln -sfn "$DEPS/node_modules" "$T/web/node_modules"; cp "$DEPS/.pw-live.config.ts" "$T/web/.pw-live.config.ts"
  # Test-only overlay (never product code): spec files in $BASE/suite-overlay/<target sha>/ replace the target's copies before
  # the live suite runs, e.g. a de-flaked map-card test. Each overlaid file's sha256 goes into the receipt.
  OV="$BASE/suite-overlay/$want"
  if [ -d "$OV" ]; then for f in "$OV"/*.spec.ts; do [ -f "$f" ] || continue
    cp "$f" "$T/web/tests/e2e/$(basename "$f")"; note "SUITE OVERLAY $(basename "$f") sha256 $(sha256sum "$f" | cut -c1-16)"; done; fi
  if [ "$want" != "$have" ]; then
    note "RELEASE GATE FAILED: suite tree $have is not the target $want"; state=gate_failed
  else
    S="$(mktemp)"
    (cd "$T/web" && if [ "$GATE" = fast ] && [ -z "${ATLAS_SUITE_CMD:-}" ]; then
      eval "ATLAS_MODE=public BASE_URL=https://growthatlas.in timeout 900 npx playwright test -c .pw-live.config.ts ${ATLAS_FAST_SPECS:-tests/e2e/visitor-matrix.spec.ts} -g \"\$ATLAS_FAST_GREP\" --reporter=line"
    else eval "${ATLAS_SUITE_CMD:-ATLAS_MODE=public BASE_URL=https://growthatlas.in timeout 2400 npx playwright test -c .pw-live.config.ts $LIVE_SPECS --reporter=line}"; fi) >"$S" 2>&1
    src=$?; sed 's/\x1b\[[0-9;]*[A-Za-z]//g' "$S" >>"$L"
    note "LIVE SUITE on $want exit=$src: $(sed 's/\x1b\[[0-9;]*[A-Za-z]//g' "$S" | grep -E '^\s+[0-9]+ (passed|failed|skipped|flaky)' | tr -s ' ' | paste -sd';')"
    sed 's/\x1b\[[0-9;]*[A-Za-z]//g' "$S" | grep -E '^\s+[0-9]+\) ' | sort -u | head -20 | sed 's/^/  failed:/' >>"$R"; rm -f "$S"
    npass="$(sed 's/\x1b\[[0-9;]*[A-Za-z]//g' "$L" | grep -oE '^\s+[0-9]+ passed' | tail -1 | grep -oE '[0-9]+' || echo 0)"
    # Playwright lists "N passed" (green first try) and "N flaky" (failed, then passed on retry) on DIFFERENT lines. A flaky test did pass: it counts
    # toward the floor, is recorded explicitly in the receipt, and is capped (ATLAS_MAX_FLAKY, default 3), never silently absorbed.
    nflaky="$(sed 's/\x1b\[[0-9;]*[A-Za-z]//g' "$L" | grep -oE '^\s+[0-9]+ flaky' | tail -1 | grep -oE '[0-9]+' || echo 0)"; nflaky="${nflaky:-0}"
    [ "$DRY" = 1 ] && nflaky=0
    note "FLAKY accounting: first-try passed=${npass:-0} flaky(passed on retry)=$nflaky effective=$(( ${npass:-0} + nflaky )) floor=$MINPASS max_flaky=${ATLAS_MAX_FLAKY:-3}"
    if [ "$nflaky" -gt "${ATLAS_MAX_FLAKY:-3}" ]; then note "RELEASE GATE FAILED: $nflaky flaky tests exceed the cap ${ATLAS_MAX_FLAKY:-3} (investigate the intermittent failures, do not raise the cap to pass)"; state=gate_failed; fi
    npass=$(( ${npass:-0} + nflaky ))
    [ "$DRY" = 1 ] && [ -n "${ATLAS_SUITE_CMD:-}" ] && npass="$MINPASS"  # stubbed suites print no Playwright summary
    if [ $src -eq 0 ] && [ "${npass:-0}" -lt "$MINPASS" ]; then
      note "RELEASE GATE FAILED: live suite passed only ${npass:-0} tests (floor $MINPASS; 148 listed)"; state=gate_failed
    elif [ $src -ne 0 ]; then
      note "RELEASE GATE FAILED: live suite red after CANARY OK (no rollback: the canary passed; see the failed lines)"; state=gate_failed
      host "printf 'DEPLOYED %s but the live browser suite failed at %s (receipt %s on the deploy host).\n' '$want' \"\$(date -u +%FT%TZ)\" '$R' > /opt/realty-atlas/REVISION.STATUS"
    fi
  fi
fi
if [ "$GATE" = fast ] && [ "$state" = deployed ]; then
  if smoke; then note "LIVE SMOKE ok (fast gate)"; else note "RELEASE GATE FAILED: live smoke"; state=gate_failed; host "printf 'DEPLOYED %s but the live smoke failed at %s (receipt %s on the deploy host).\n' '$TARGET' \"\$(date -u +%FT%TZ)\" '$R' > /opt/realty-atlas/REVISION.STATUS"; fi
fi
note "END state=$state (gate=$GATE; full log $L)"
case "$state" in deployed) exit 0 ;; refused) exit 2 ;; gate_failed) exit 4 ;; *) exit 1 ;; esac
