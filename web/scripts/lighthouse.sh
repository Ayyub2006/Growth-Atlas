#!/bin/sh
# Lighthouse CLI (the PageSpeed Insights engine) against the preview, mobile and desktop, 5 runs per page (median), each started only when the 1-minute load average is below 1.5, SERIALLY, a fresh
# Chrome per run. Run inside the Playwright image on the compose host with a real /dev/shm (see web/PERF.md):
#   docker run --rm --shm-size=1g --network host -v $PWD:/repo -w /repo/web mcr.microsoft.com/playwright:v1.52.0-noble sh scripts/lighthouse.sh
# Without --shm-size the default 64 MB /dev/shm crashes the tab (TARGET_CRASHED, no LCP): the 2026-11-25 gate lost 17 of 30 reports to it.
# Output: $LH_OUT/<form>-<page>-<n>.json plus <form>-<page>-<n>.diag.json (exit code, attempts, stderr tail) for every run;
# node scripts/lh-summary.mjs prints the median table and scripts/lh-gate.mjs keeps diagnostics of invalid runs in perf/runs/.
set -u
# Load gate (Nash, 2026-11-25): TBT, and so the mobile score, swings with host load (same SHA read India 91 then 95 twelve minutes apart).
# Before EVERY run wait until the host CPU is quiet: busy share over a 5 s sample of /proc/stat below LH_MAX_BUSY_PCT (default 25, about one of
# four cores). Each run has its OWN wait budget LH_RUN_WAIT_S (default 120 s), so Chrome's own cooldown can never exhaust a shared budget.
# A run whose budget runs out marks the whole gate INCOMPLETE in load.json (never a pass, never a fail). The thresholds are not lowered.
MAX_BUSY="${LH_MAX_BUSY_PCT:-25}"; RUN_WAIT_S="${LH_RUN_WAIT_S:-120}"; incomplete=""; WAITS=""; LOAD_MAXBUSY=0
load1() { awk '{print $1}' /proc/loadavg; }
LOAD_START="$(load1)"
busy_pct() { # CPU busy share (0-100) over 5 s, from /proc/stat
  a="$(awk '/^cpu /{print $2+$3+$4+$7+$8+$9, $2+$3+$4+$5+$6+$7+$8+$9}' /proc/stat)"; sleep 5
  b="$(awk '/^cpu /{print $2+$3+$4+$7+$8+$9, $2+$3+$4+$5+$6+$7+$8+$9}' /proc/stat)"
  echo "$a $b" | awk '{d=$4-$2; print (d>0)?int(($3-$1)*100/d):100}'
}
# CPU taken by OTHER tenants during one run: host busy jiffies delta minus this container's own cgroup usage (Chrome + Lighthouse),
# as a share of all CPU time. A quiet START does not protect a run (another agent's batch lifted the load 1.3 to 4.0 mid-run).
NCPU="$(nproc)"
host_stat() { awk '/^cpu /{print $2+$3+$4+$7+$8+$9, $2+$3+$4+$5+$6+$7+$8+$9}' /proc/stat; }
own_usec() { awk '/^usage_usec/{print $2}' /sys/fs/cgroup/cpu.stat 2>/dev/null || echo 0; }
others_pct() { # args: busy0 total0 own0 busy1 total1 own1
  awk -v b0="$1" -v t0="$2" -v o0="$3" -v b1="$4" -v t1="$5" -v o1="$6" 'BEGIN{d=t1-t0; if(d<=0){print 100; exit} x=((b1-b0)*10000-(o1-o0))/(d*10000)*100; if(x<0)x=0; print int(x)}'
}
MAX_OTHERS="${LH_MAX_OTHERS_PCT:-25}"; ATTEMPTS="${LH_CONTENDED_ATTEMPTS:-3}"; INVALIDS=""
quiet() { # 0 when quiet; 1 when this run's budget is spent. Sets WAITED and BUSY.
  WAITED=0
  while :; do
    BUSY="$(busy_pct)"; [ "$BUSY" -gt "$LOAD_MAXBUSY" ] && LOAD_MAXBUSY="$BUSY"
    [ "$BUSY" -lt "$MAX_BUSY" ] && return 0
    [ "$WAITED" -ge "$RUN_WAIT_S" ] && return 1
    sleep 5; WAITED=$((WAITED+10))
  done
}
BASE="${BASE_URL:-http://127.0.0.1:8088}"
OUT="${LH_OUT:-/tmp/lh}"; mkdir -p "$OUT"; rm -f "$OUT"/*.json
export CHROME_PATH="$(node -e 'console.log(require("@playwright/test").chromium.executablePath())')"
RUNS=5 # the gate expects exactly 5 reports per page and preset (median of 5)
fails=0
valid() { node -e 'const r=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const a=r.audits||{};process.exit(["largest-contentful-paint","cumulative-layout-shift","total-blocking-time"].every(k=>Number.isFinite(a[k]&&a[k].numericValue))&&!r.runtimeError?0:1)' "$1" 2>/dev/null; }
for form in mobile desktop; do
  preset=""; [ "$form" = desktop ] && preset="--preset=desktop"
  for spec in india:/ gujarat:/gujarat ahmedabad:/gujarat/ahmedabad bopal:/gujarat/ahmedabad/bopal project:/projects/37290; do
    name="${spec%%:*}"; path="${spec#*:}"
    i=1
    while [ "$i" -le "$RUNS" ]; do
      quiet || incomplete="$form $name run $i: host CPU stayed above ${MAX_BUSY} percent busy for ${RUN_WAIT_S} s"
      [ -z "$incomplete" ] || { WAITS="${WAITS:+$WAITS,}{\"run\":\"$form-$name-$i\",\"waited_s\":$WAITED,\"busy_pct\":$BUSY}"; break 3; }
      f="$OUT/$form-$name-$i.json"; contended=0
      while :; do
        attempts=0; code=1
        set -- $(host_stat); b0=$1; t0=$2; o0="$(own_usec)"
        while [ "$attempts" -lt 2 ]; do # one retry, in a fresh Chrome (a run that produced no usable report)
          attempts=$((attempts+1))
          npx --yes lighthouse@12.2.1 "$BASE$path" $preset --quiet --output=json --output-path="$f" --max-wait-for-load=45000 \
            --only-categories=performance,accessibility,best-practices,seo --chrome-flags="--headless=new --no-sandbox --disable-dev-shm-usage" >/dev/null 2>"$OUT/err.tmp"
          code=$?
          valid "$f" && break
        done
        set -- $(host_stat); OTHERS="$(others_pct "$b0" "$t0" "$o0" "$1" "$2" "$(own_usec)")"
        [ "$OTHERS" -lt "$MAX_OTHERS" ] && break
        # contended mid-run: keep the report under another name, record it as INVALID (never silently dropped), run again
        contended=$((contended+1)); cp "$f" "$OUT/invalid-$form-$name-$i-$contended.json" 2>/dev/null
        sc="$(node -e 'try{const r=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));console.log(Math.round(r.categories.performance.score*100)+","+Math.round(r.audits["total-blocking-time"].numericValue))}catch(e){console.log("null,null")}' "$f")"
        INVALIDS="${INVALIDS:+$INVALIDS,}{\"run\":\"$form-$name-$i\",\"attempt\":$contended,\"others_cpu_pct\":$OTHERS,\"performance\":${sc%,*},\"tbt_ms\":${sc#*,}}"
        if [ "$contended" -ge "$ATTEMPTS" ]; then incomplete="$form $name run $i: other tenants used $OTHERS percent of the CPU during the run, $ATTEMPTS attempts"; break 4; fi
        quiet || { incomplete="$form $name run $i: host CPU stayed above ${MAX_BUSY} percent busy for ${RUN_WAIT_S} s"; break 4; }
      done
      WAITS="${WAITS:+$WAITS,}{\"run\":\"$form-$name-$i\",\"waited_s\":$WAITED,\"busy_pct\":$BUSY,\"others_cpu_pct\":$OTHERS,\"contended_attempts\":$contended}"
      node scripts/lh-diag.mjs "$OUT/$form-$name-$i.diag.json" "$code" "$attempts" "$OUT/err.tmp"
      valid "$f" || { echo "lighthouse run invalid: $form $name $i (exit $code, $attempts attempts)" >&2; fails=$((fails+1)); }
      i=$((i+1))
    done
  done
done
rm -f "$OUT/err.tmp"
if [ -n "$incomplete" ]; then status=incomplete; else status=ok; fi
printf '{"status":"%s","reason":"%s","max_busy_pct_allowed":%s,"load1_start":%s,"load1_end":%s,"max_busy_pct_seen":%s,"pinning":"%s","invalid_runs":[%s],"runs":[%s]}\n' "$status" "$incomplete" "$MAX_BUSY" "$LOAD_START" "$(load1)" "$LOAD_MAXBUSY" "${LH_PINNING:-none}" "$INVALIDS" "$WAITS" > "$OUT/load.json"
[ -z "$incomplete" ] || { echo "INCOMPLETE: $incomplete" >&2; exit 0; } # exit 0 so the gate still records the INCOMPLETE state
[ "$fails" = 0 ] || { echo "$fails lighthouse runs invalid" >&2; exit 1; }
echo done
