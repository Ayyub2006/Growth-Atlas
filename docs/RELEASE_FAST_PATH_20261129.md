# Release fast path (Nash, 2026-11-29): reviewable

**Policy.** The ~20 min full live suite (357 tests) is for MATERIAL changes and a periodic broader gate. A low-risk visual/content follow-up ships on: typecheck + build, focused browser tests (local), CANARY on the deployed build, focused LIVE browser tests, live smoke. The receipt states the narrowed scope. This is a smaller gate, not a weaker one: same canary, same rollback, same chain.

## Works today, no runner edit (existing overrides)
```
ATLAS_FORCE_AGENT_HOURS=yes ATLAS_REQUIRE_LIVE=<live sha> \
ATLAS_MIN_PASS=<focused tests that should pass> \
ATLAS_SUITE_CMD="ATLAS_MODE=public BASE_URL=https://growthatlas.in timeout 900 npx playwright test -c .pw-live.config.ts tests/e2e/visitor-matrix.spec.ts -g '<focused pattern>' --reporter=line" \
/root/atlas-release/oneshot-fast-force.sh <target sha> <live sha>
```
**Recording the scope (the wrapper does NOT):** the receipt's `overrides:` line is built with `grep -oE '^ATLAS_[A-Z_]+=[^ ]*'`, so it cuts `ATLAS_SUITE_CMD` at its first space and cannot carry the pattern. Before launching, write a scope file `/root/atlas-release/receipts/focused-gate-<target sha7>.txt` holding the full command, the pattern, the expected test count and the sha256 of that file, and add one line to `receipts/waivers.txt` naming the reason, the file path and its sha256. The receipt itself then shows the outcome (`LIVE SUITE ... exit=0: N passed`, the floor in the FLAKY accounting line, `END state=deployed`); after the release, check that N equals the scope file's count.

Example pattern for the Gujarat dataset/map work (13 tests live): `portal asking-price city map|Asking-price map jump|Ahmedabad compares|gujarat-listings dataset page|city-listings dataset page|link to the portal asking-price dataset|header section nav|every sitemap page|no sideways scroll at 320px`. Then a manual live smoke (200 on `/`, `/gujarat`, `/gujarat/ahmedabad`, the two dataset pages, `/api/v1/datasets`, `/sitemap.xml`).

## Conditions (use the fast path only if ALL hold)
1. No material path changed between live and target: no `platform/migrations/`, `deploy/`, dependency files, `next.config`, Dockerfile/compose, the API (`platform/src/atlas_platform/api/`, `web/app/api/`), middleware, or auth/payment/checkout/webhook/token/upload/admin code.
2. Local: `tsc --noEmit`, unit tests, a local build, and the focused browser tests for the touched pages are green.
3. Chained from the live revision (`ATLAS_REQUIRE_LIVE`, rollback = live) as always; canary must be OK; no rollback bypass.
4. A FULL gate runs for any material change, after at most 5 consecutive fast releases, or on request, and once at the end of a work session.

## Staged, not installed: runner v2 (`/root/atlas-release/oneshot-fast-force.v2.sh`, same code in `deploy/oneshot_release.sh`)
Adds `ATLAS_GATE=fast` with `ATLAS_FAST_REASON` and `ATLAS_FAST_GREP`: the runner itself REFUSES fast unless conditions 1 and 4 hold (material-path diff between rollback and target, <= 60 files, < 5 fast releases since the last full), runs the focused tests with a floor of 5, runs the live smoke, and writes `GATE=fast reason=... files_changed=...` plus `END state=deployed (gate=fast ...)`. Default stays full. Dry tests (all pass, `bash deploy/test_oneshot_release.sh`): refused without reason / without pattern / on material paths / when a full gate is due; smoke failure fails the gate; default is full. **Install only after the running 63ce15a gate ends** (atomic `mv`, never an in-place edit of a running script: bash reads scripts incrementally).

## Interrupting a running suite (why we do not)
After CANARY OK a killed or red suite records `gate_failed` and writes `REVISION.STATUS` on the host (no rollback), which makes the next chained release refuse until a new passing gate; killing the wrapper itself leaves no END line. Let a started gate finish.

## Gate-selection refinements (2026-11-29, after cd95b90)
- **Single-page / sitemap additions:** do not run `every sitemap page` (it crawls ~170 URLs, ~1.4 min). Gate on (a) the new URL present in `/sitemaps/country` (or the matching sitemap), and (b) one page assertion: 200, `index, follow`, canonical, one `h1`. Keep the full sitemap crawl for the periodic broad gate or a material sitemap rewrite.
- **Batch low-risk copy/visual fixes before one host build** when practical: a host build is ~5 to 6 min, so group related fixes instead of one release each.
- **Material migration/API change:** run focused migration/API integration checks before committing and let the release gate be the one full suite; rerun the full platform suite only for shared code (`conftest`, `migrate`, core schema) or a specific failure.

## Correction (2026-11-29, after 692de17): the cap is a hard stop
The runner refuses a sixth consecutive fast release. After fast release 5 of 5 (692de17) the NEXT release of ANY kind needs the full live browser gate on its final SHA. So: batch a meaningful set of ready changes first, run targeted local tests while developing, then one full live gate. A full platform (Python) suite is still only for shared code changes.
