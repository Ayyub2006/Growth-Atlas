# v6 GujRERA projects vs the public register (2026-11-28, read-only comparison)

Join key: v6 `prj_reg_id` = public `entity.source_key` (GujRERA's own project id). Nothing was merged or published.

| | public `gujrera_latest` | v6 `gujrera_projects_gujarat` (staged) |
|---|---|---|
| projects | 17,129 (all Gujarat districts) | 9,951 (Ahmedabad 4,882, Vadodara 2,949, Gandhinagar 1,685, Surat 435) |
| id range | 12 to 32,774 | 12 to 32,770 |
| observed | register snapshot of 24 Nov | 24 to 27 Nov 2026 |

- **Overlap: 9,951 of 9,951.** v6 has 0 ids the public register lacks; the public register has 7,178 v6 does not. **v6 is a strict subset, not a replacement: replacing `gujrera_latest` with it would lose 7,178 projects and 11+ districts.**
- **Agreement on the overlap:** declared start date equal on 9,951/9,951; completion date equal on 9,949 (2 differ: review before any overwrite).
- **What v6 adds (over those 9,951):** `status` (new 7,439, ongoing 2,475, completed 37; 100% filled), `months_delayed` (7,407), unit inventory `units` (9,929 projects), `land_area` (7,261), `pin` (6,222). Amendments and extensions are empty in this drop.
- **Recommendation:** keep the public register as is. Publish v6 later as a complementary enrichment keyed on the project id (status, months delayed, unit inventory) for its four districts, labelled with its observed dates; review the 2 completion-date differences first. Needs its own contract (`gujrera_projects` is shape-validated already) and a merge target next to, not over, `gujrera_latest`.

## Addendum (field-level, same day; confirmed by an independent name+district match)
- **Two independent matches agree:** by id (`prj_reg_id` = `entity.source_key`) 9,951 of 9,951, and on that join the project name is identical for 9,950; by normalised name + district 9,950 of 9,951 (the one miss is `'@ EIGHT`, Ahmedabad). v6 adds essentially **no new projects**. (A match of `prj_reg_id` against any other public column, such as `reg_no` or `entity.id`, finds far fewer: the key is `entity.source_key`.)
- **Freshness:** public rows were last seen 24 Nov 2026; v6 observed them 24 to 27 Nov. Slightly fresher, not a different population.
- **Field deltas on the 9,951:** PIN adds 0 (same on all 6,222 that have one); declared cost adds 178 projects; land area adds 54; completion date changed on 2 (Kalash 2026-06-27 -> 2027-10-26, SAHJANAND SAFAL 2026-03-28 -> 2027-03-27: later dates, consistent with the fresher observation); start date identical on all.
- **What is genuinely new:** project `status` (new / ongoing / completed), `months_delayed` (7,407) and the unit inventory (9,929). That is a modest enrichment of four districts, not a coverage gain.
- **Decision:** do not count v6 GujRERA as new coverage and do not replace anything with it. Treat it as a small enrichment candidate (status, delay, units, the 2 date updates) and put the larger new-data effort into sources that add rows or time: Gujarat listings (compare first) and repeat city drops.

## Addendum 2 (2026-11-29 IST): `months_delayed` carries no signal; what the pipeline dataset publishes
- **`months_delayed` is 0 on every one of the 7,407 projects that carry it** (min 0, max 0; none positive, none negative). A delayed share built on it would read 0% and mean nothing, so it is NOT summarised or shown. (The earlier "months_delayed on 7,407" counted non-empty cells, not delays.)
- **What IS published** (migration 0058, dataset `gujrera_pipeline_summary`, district x status, aggregates only): the register's recorded registration status mix (not construction progress); declared units by class from the unit inventory (9,929 of 9,951 projects have one; as filed, not homes sold or finished); and `completion_passed` = projects whose declared completion date has passed while the recorded status is not `completed` (6,051 of 9,951 in the 24 to 27 Nov observation). That last one compares two register fields; it is NOT verified late delivery and not a forecast (the register may simply not have been updated).
- **Scope stays honest:** four districts (Ahmedabad, Vadodara, Gandhinagar, Surat), alongside the full register, replacing nothing. Each district shows its own latest drop with its oldest and newest observation date; a later partial drop improves its own districts and never removes another's rows.
- **Still open:** the 2 completion-date differences are not applied (review first); bookings (`units_booked` is empty on about half the lines) are not summarised.
