# Next data publication plan (2026-11-28)

Order revised after the field-level GujRERA comparison (v6 GujRERA adds no new projects): listings and repeat city drops add rows or time, so they come first.

Principle: keep every current estimate visible; add data in small, reversible, labelled steps (source, capture date, usable count). Approximate is fine; unlabelled is not.

| # | Dataset | Rows | Why | First step (no publish) | Publish when |
|---|---|---|---|---|---|
| 3 | **v6 GujRERA enrichment** (small: no new projects; status, delay, units, 178 costs, 54 areas, 2 date updates) (status, months delayed, unit inventory, land area, PIN) for Ahmedabad, Vadodara, Gandhinagar, Surat | 9,951 projects, all already in the public register (see `V6_GUJRERA_COMPARE_20261128.md`) | Adds what the register lacks: 7,439 new / 2,475 ongoing / 37 completed, delay on 7,407, units on 9,929 | contract + a merge table NEXT TO `gujrera_latest` keyed on project id; review the 2 completion-date differences | rehearsal on the throwaway DB matches the compare counts; area/city pages get a status mix and delayed share, each labelled with the observed date |
| 1 | **v6 Gujarat portal listings** (9 `listings_*_latest`, 92,631 rows; 9 `*_observations`, 137,120) | MagicBricks sale 49,030, rent 16,204, commercial 4,333; Houssed 8,122; SquareYards 5,496 + 1,371 + 7,751 projects | A fresher, per-source view for Gujarat areas | DONE (`V6_LISTINGS_COMPARE_20261128.md`): 24,856 distinct ids (49,030 rows are page repeats), 60% overlap with the live feed, same price shape, ~3x the Ahmedabad flats. Next: a deduplicated Gujarat city asking-summary adapter, as a second labelled dataset; do NOT replace the current price source | only as a labelled additional source, never silently blended |
| 2 | **Repeat city drops** (the five-city dataset) | 87,280 per drop | A second capture turns snapshots into a short series (the page already shows age and 'older snapshot') | next MacPc drop: stage, relabel, merge, report (playbook) | every drop, no review wait; the report flags staleness |
| 4 | **75 family-routed v6 tables** (reference, context, places) | various | useful context, but only routed by file name | review exact shape and geography table by table | per table, after its own contract names fields, key and geography |

Guards: a drop that is a subset never replaces the live source (check id overlap first, as for GujRERA); relabel and merge stay gated on the recorded receipt; the operator report flags `OLDER SNAPSHOT` but never withholds. ERR-017 (home hydration #418) stays open and separate.
