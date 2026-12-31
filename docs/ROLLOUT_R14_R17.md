# Rollout plan for r14 to r17 (prepared 2026-11-27 ~00:10 UTC; nothing armed)

**Branch:** wt-release main. Each candidate includes the ones before it, so a later SHA carries every earlier release.

| Release | Web target (last web change) | Contents | Fable | Tests |
|---|---|---|---|---|
| r14 | afca910 | Home map metric switch (RERA by default), ranking beside the map, 0px-map guard | PROCEED (round 2) | Affected suites 212 passed; broad run on a26e302: 233 passed |
| r15 | 0d209dd | MapView without IntersectionObserver: no retry loop; bounded reveal | PROCEED | Map and keyboard suites 194 passed |
| r16 | 12511df | Map skip link; area copy (older evidence; unit-supply sources) | PROCEED (round 2) | Affected suites 221 passed; area tests 59 passed |
| r17 | 6b830e0 | Area map sibling links and full index; crowded-dot copy; planner invalid and pending states; Maharashtra regression test | Round 2 blocker fixed; no third round needed | Focused tests 18/18; broad run on 6b830e0 started 00:07 |

## Gates (unchanged)
- Chain on the previous live SHA with `ATLAS_REQUIRE_LIVE`, the previous receipt ending `deployed`, and no host note.
- The same frozen runner (sha256 28f20d54).
- The 14:00–23:00 UTC deploy guard.
- r14 is armed only after **r13's live gate is verified**: 9472fbb running, receipt `deployed`, no note.

## Realistic schedule
The current chain ends with r13 at 11:30 UTC on 27 Nov: about 12 minutes typically, 2 hours at worst.

**Recommended: ONE combined release, r14+ (target = the r17 SHA, which includes r14–r16).** Four 2-hour slots would push r17 to 06:30 on 28 Nov. A combined release reaches production on the first slot after r13.
- **Slot A:** 12:45 UTC on 27 Nov, only if r13 is verified live by then. Arm it by hand then. Typical runtime is about 12 minutes, which finishes well before the 14:00 guard. The guard is checked when the deploy starts.
- **Slot B (fallback):** 2026-11-27 23:05 UTC.
- **Gates for the combined release:**
  - a broad local run on the target (in progress);
  - the live suite floor of 100 passing tests;
  - the 5 known local-edge tests rechecked on live afterwards.
- **Rollback:** 9472fbb (r13).
- **Why one release is still safe:** every unit was Fable-reviewed and browser-QA'd on its own. The combined live suite exercises all of them together, and a failed canary rolls back as one unit.
- **Alternative:** if Nash prefers smaller steps, run r14 then r15–r17 as two releases (Slot A/B for r14, then the next permitted slot).

## Before arming (checklist)
1. r13 is verified live.
2. The broad run on the target is clean apart from the 5 known local-only failures.
3. Write the runbook `RELEASE_14C_*.md`.
4. Copy the frozen runner and check its hash.
5. Create a persistent unit chained on 9472fbb.
6. Run a dry-run of the unit (`systemd-analyze verify`).

## After deploy
- Live: switch QA, real tiles, the Maharashtra and search checks (r9c), the planner, the area index.
- Re-run the SEO and performance baselines.
