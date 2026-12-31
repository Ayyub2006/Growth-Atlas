# Atlas release 15 (DRAFT, NOT SCHEDULED): MapView without IntersectionObserver

> **Status:** unscheduled. This release sits after r14 in the chain. Neither r14 nor r15 is armed until r13's live gate is verified.

## Contents (afca910..6846ab9)
- **Backlog 16 (Fable, r14 round 2):** without IntersectionObserver, a hidden map retried in a tight loop: 12,201 load attempts in 2 s.
  - The map now loads once its box has width, detected by ResizeObserver.
  - Without ResizeObserver, MapView re-checks the width on the `change`, `hashchange` and `resize` events. There is no polling.
- **QA hook:** `data-attempts` on the map box, counting load attempts. It is never reset.
- **Backlog 15:** the orphan jump-link CSS comment is removed.

## Evidence
- **Positive controls:**
  - With the old fallback, the attempts assertion fails with 12,201.
  - With the event re-check removed, the no-ResizeObserver variant never attempts a load when the map is revealed (fails).
  - With the fix, the no-IntersectionObserver tests pass 16/16 over 2 repeats.
- **Variant without both observers:** MapLibre itself constructs a ResizeObserver, so the map cannot draw and the "unavailable" notice shows. That test checks MapView's own contract: no loop while hidden, and a load attempt on reveal.
- **Map and keyboard specs on 6846ab9** (visitor-matrix, layer-keyboard, map-layers): 194 passed, 6 skipped, 1 failed. The failure is the known local-only public-API 403.
- **Fable:** PROCEED. It found no leaks or double loads, `wide()` is correct on every path, and `data-attempts` is safe to ship. `data-attempts` counts effect runs, not network loads. Its suggested `ponytail:` comment, which names the no-observer ceiling, was added (comment only).
- **Third Eye:** the map and keyboard suite completed all 201 tests: 194 passed, 6 skipped, and 1 failed (the known local-only 403).
- **Still to run:** a broad run before arming. r15 follows r14 in the chain.
