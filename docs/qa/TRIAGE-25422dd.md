# Live e2e triage, preview 25422dd (run stopped at 39/213, 22 failures)

Log: `e2e-full-25422dd.log` (raw), `e2e-full-25422dd.clean.log` (ANSI stripped). Run: full suite vs https://growthatlas.in, 1 worker.

| # | Spec | Cases | Class | Evidence / action |
|---|------|-------|-------|-------------------|
| 1 | a11y-regions.spec.ts:6 | 1 | OBSOLETE selector | Expects old-template `.tablewrap` on Bopal; boards use `<details>` tables. Rewrite for board tables (focusable summary, labelled table). |
| 2-12 | ad-render.spec.ts | 11 | FEATURE GAP (not test-only) | Board ad boxes are static placeholders (`v.ad.*` copy); no `data-ad-slot`/AdSlot is wired into the generated boards, so live ad serving, beacons and renewals do not run on board pages. Real product regression vs release 2 (Nash: >= 5 native ads per page). Needs AdSlot inside the board ad boxes, then re-target the spec. |
| 13 | analytics.spec.ts:60 | 1 | ENVIRONMENT | Reads the DB via `docker exec realty-atlas-db-1` on the local host; that container lives on ucrscraper. Run in its intended local stack, not against live. |
| 14-22 | budget-lens.spec.ts | 9 | OBSOLETE selector + PARTIAL FEATURE GAP | Specs drive the old BudgetLens component (type switch, typed budget field). The Area board has a slider on the budget-lens API only: no type switch, no typed field. Decide: port those controls into the board, or retire the cases. |

Not reached (stopped): 174 cases. Next: focused live visitor matrix (`tests/e2e/visitor-matrix.spec.ts`), then rewrite the obsolete specs and wire AdSlot into the boards.
