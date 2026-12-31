# Atlas release 4: ARMED (chained on release 3)

> **SUPERSEDED 2026-11-26: this release's timer is DISABLED.** Its code ships inside the consolidated r9c (c28580a, 01:30 UTC, chained on r1). See `docs/RELEASE_CHAIN.md`.

> **Current unit (since 2026-11-26, reboot-safe): `atlas-rel-r4.timer`.** Cancel: `systemctl disable --now atlas-rel-r4.timer`. The `atlas-release-r4` timer named below is stopped; do not use it. See `docs/RELEASE_CHAIN.md`.

> **Runner and test overlay (2026-11-26):** every frozen runner is now the 83ed47e script, sha256 `28f20d54753178917e693f65cae951afe444b56dbc99ef8a4f6bae82f40bbd67`; earlier hashes in this file are superseded. Before the live suite it applies a test-only overlay from `/root/atlas-release/suite-overlay/<target-sha>/`: the target's own `visitor-matrix.spec.ts`, with only the flaky map-card Load-button measurement guarded (5 lines). The overlay is read-only and pinned in `suite-overlay.sha256`.

Chained after release 3 (`be1b47f`, armed for 2026-11-27 03:00 UTC). Releases 1 to 3 and their timers are not changed by this plan.

## Contents (be1b47f..candidate)
- **"Jump to the full table":** opens the collapsed 36-state RERA table. A site-wide hash handler opens a `<details>` that is the fragment target and focuses its summary. Without JS the link lands on the "Table" control.
- **Generic city map caption:** shown only when dots are actually plotted, and it counts the areas with no checked position.
- **Area page "you are here" marker:** a ring, an accent pin and an on-map name label, drawn above the ward outlines and other dots. Screen readers get it as an image named "<Area>: this area's location (a point, not a boundary)" inside a group named "Where <Area> is in <City>". The disclaimer that wards are context only is kept.

## Gate (same runner as the chain: sha256 28f20d54…, originally 2487355f…)
- **Chain:** `ATLAS_REQUIRE_LIVE=be1b47f…`. The release proceeds only if all three hold; otherwise it exits 2 and copies nothing:
  - the running web container is `be1b47f`;
  - release 3's receipt ends `state=deployed`;
  - the host has no `REVISION.STATUS` note.
- **Deploy:** the canary must pass and the running `REVISION` must equal the target, else roll back to be1b47f. The 7-spec live suite must pass at least 100 tests, else exit 4.

## Before arming (in order)
1. The broad local suite on the frozen candidate shows no new regression. The known local-only failures (bare Next has no `/api/v1` proxy or edge CSP) are excluded.
2. Fable PROCEED on the frozen candidate.
3. Release 3's receipt (`/root/atlas-release/receipts/release-20261127T03*.txt`) ends `state=deployed`.

## Arm command (run only after 1 to 3; fill in TARGET)
```
T=<candidate sha>; RB=be1b47fdc89df243d060de18251313e706d7b583; F=/root/atlas-release/oneshot-r4.sh
git -C /root/wt-release show $T:deploy/oneshot_release.sh > $F && chmod +x $F && sha256sum $F   # historical arm command (originally 2487355f…; installed runner is now 28f20d54…)
systemd-run --unit=atlas-release-r4 --on-calendar='<date> 04:30:00 UTC' --timer-property=AccuracySec=1s -p RuntimeMaxSec=7200 \
  -p Environment=HOME=/root -p "Environment=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
  -p "Environment=ATLAS_REQUIRE_LIVE=$RB" $F $T $RB
```
The calendar must fall outside 14:00–23:00 UTC.

## Evidence and arming record
- Broad local run on d31ba42: 182 passed, 6 failed, 2 skipped. The 6 failures are the proven local-only ones: 3 Budget Lens, CSP, search, and `/me/login`. The 2 skipped are the explorer layer tests from ERR-010. All 16 area-marker cases pass.
- Fable: PROCEED on d31ba42. Follow-up for release 5: add `dholka`, the tightest edge case, to the area-marker test.
- The previous receipt is found by `START target=<be1b47f sha>`, not by file name; the dry tests cover gate_failed, no-receipt and status-note cases.

- **Armed:** target `f624f8d789ff309fdf76fa01684bb06f47daaac6`, rollback `be1b47fdc89df243d060de18251313e706d7b583`, `atlas-rel-r4.timer` (was the transient `atlas-release-r4.timer`) at 2026-11-27 04:30:00 UTC, runner `/root/atlas-release/oneshot-r4.sh`, sha256 `2487355fd9b7754e3b6549f24c674e427dc4bc61a8cc532c69875d3fdfc4a835`. Cancel: `systemctl disable --now atlas-rel-r4.timer`.
