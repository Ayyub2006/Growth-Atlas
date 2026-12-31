# GIFT City data audit: words joined by case in register addresses (2026-11-27)

**Trigger:** Nash asked to "validate and map all the data in GIFT City correctly" and to "map correctly all the areas or city names under Gujarat". Third Eye found entity 22450 (Landmark Living) in the GIFT City fallback zone.

**Root cause.** The address reads "GIFT City RoadNr Dholakuva …". `tokens()` read "roadnr" as one word, so the `gift city road` exclusion never matched, and the bare alias `gift city` claimed the project. External sources place it in Randesan/Urjanagar, Gandhinagar (Aurum mirror: Moje Randesan; PropTiger). Before any republish, read the original GujRERA record to confirm.

**Fix (commit 5ca55f8, platform, NOT deployed):** `tokens()` now also splits words joined by case: lower→Upper ("RoadNr") and UPPER→Upper+lower ("GIFTCity"). The regression tests failed before the fix and pass after:
- an outside pointer address is not placed in GIFT City;
- genuine GIFT City addresses still match;
- "GIFTCity SEZ" maps to the SEZ-IFSC zone.

Locality, gujrera, seed and publish tests: 69 passed. The 2 failures are pre-existing and also fail on HEAD (engine gazetteer copy drift; `psycopg_pool` missing locally).

## Effect on production data (read-only replay of `_assign_projects`, old tokenizer vs new)
**GIFT City (1,685 projects in Gandhinagar district): 2 change.**
- 22450 leaves the GIFT City fallback zone (the intended fix).
- 21281 joins "GIFT City (zone not stated)". Check this one by hand.

**Ahmedabad (4,882 projects): 221 change.**

| Change | Count | What it means |
|---|---|---|
| Unmatched → placed | 161 | Joined words such as "…RoadSouth Bopal" now resolve. Gains. |
| Placed → a different area | 9 | All sampled cases are "…RoadSouth Bopal" moving from Bopal to **South Bopal**, which is correct. |
| Placed → ambiguous (review) | 45 | The address really names two places. Examples: "Science City RoadSola" (on Science City Road, in Sola); "…RoadSouth Bopal, Bopal". The old placement relied on the swallowed word, so a human review is more honest. These projects leave their area's count until reviewed. |
| Unmatched → ambiguous | 6 | Newly visible ambiguity; goes to review. |

## Rollout (NOT done; needs review first)
1. **Codex review** of 5ca55f8 and this audit (no Fable, per Nash).
2. **Confirm** 22450 and 21281 against the GujRERA source.
3. **Optional follow-up to cut the 45 reviews:** treat "<place> Road" as a pointer when another locality follows. Examples: "science city road", "sindhu bhavan road", "safal parisar road". Add these as exclusion phrases in the gazetteer YAML, not in code.
4. **Deploy and republish:**
   - deploy the platform/API, then run publish;
   - compare the GIFT buckets (currently 12 / 7 / 2) and the Ahmedabad area counts before and after;
   - this is a production data change, so take a snapshot first and keep a rollback path.
5. **Release-order dependency (Third Eye, verified):** every release is NOT web-only. `deploy/sync.sh:17` archives `web deploy docs platform`, and `deploy/deploy.sh` rebuilds `api admin web`, then runs `migrate-db`, `seed` and `publish`. A GIFT publish made before r10c would therefore be RECOMPUTED by r10c (target 6b830e0, which lacks the fix). Ship the GIFT fix only after r10c passes its live gate, inside a new release target that contains 6b830e0 plus the GIFT commits.

## Codex review (2026-11-27): do NOT deploy the global tokenizer yet; option (b) taken
- **Main (commit 029b0d4):** 5ca55f8 is reverted. Added a narrow, data-only gazetteer exclusion, `gift city roadnr`, with tests. Deploying it needs a re-seed and a publish. Expected GIFT change: entity 22450 leaves "zone not stated" (12 → 11). 21281 stays unmatched for now.
- **Staged branch `staged/tokenizer-case-split` (5ca55f8):** the global case-join split. Before it is merged:
  1. Review the 45 placed→ambiguous addresses. Most are a road name plus the actual locality.
  2. Add sourced road-pointer exclusions (for example "science city road", "sindhu bhavan extension road", "safal parisar road").
  3. Replay the full counts.
  4. QA-sample every change category. Third Eye's sample of 25 of the 161 gains looked correct, so not every gain needs manual sign-off.
  5. Then publish.
- **Codex verified:** the count is 45. 21281 (Janaadhar Mangala, "Shram MargGIFT City, Near IOC Petrol Pump") is a plausible genuine GIFT addition.

## Final narrow fix (Third Eye follow-up): split joined words for GIFT City only
- **Change:** `localities_in_address(…, split_case=True)` applies only to district-tagged cities (GIFT City), in both `match_locality_in_address` and `publish._assign_projects`.
- **Read-only production replay:** GIFT City changes exactly 2 projects: 22450 out, 21281 in. The "zone not stated" count stays 12, but its membership is now correct. Ahmedabad: 0 of 4,882 change.
- **Register fields** (`gujrera_latest`):
  - 22450 reads "GIFT City RoadNr Dholakuva …": a road pointer, in Randesan per external mirrors.
  - 21281 reads "Block No. 45, Shram MargGIFT City, Near IOC Petrol Pump, Near East Gate". The RERA mirror gives its authority as GIFT Urban Development Authority, and GIFTCL lists Janaadhar Affordable Housing.
  - Our stored fields carry no approval authority, so check the original GujRERA page before publishing.
- **Publish plan: NOT yet.**
  - The web release chain (r9c at 01:30, r10c at 04:00) syncs older targets, so publish only AFTER r10c is verified live.
  - Then deploy the platform from a commit that contains this fix and also the r10c web code (or include it in the next release target), re-seed the gazetteer, snapshot the published tables, publish, and compare GIFT buckets before and after (expected 12/7/2, with corrected membership).
  - **Rollback:** restore the snapshot.

## Entity 21281 goes to GIFT City DTA (source-cited project override)
- **Sources:**
  - GIFTCL's building list (B-DMOList.pdf, row 7): "Janadhar Mangla (DTA)".
  - The NIUA case study: built in the Domestic Tariff Zone.
  - The RERA mirror: approved by GIFT Urban Development Authority, at "Block No. 45, Shram Marg, GIFT City".
- **Mechanism:**
  - `gift_city.yaml` `project_zones` (exact reg_no plus sources) seeds `project_area_override` (migration 0052).
  - `publish` applies an override ONLY when the address matcher yields the fallback zone ("zone not stated").
  - An explicit zone in the address, or an excluded or outside address, wins and goes to `locality_review` (Third Eye's invariant).
- **Tests** (unit PostgreSQL; 72 passed, plus the 2 pre-existing failures):
  - 21281 goes to DTA;
  - 22450 is not placed;
  - an unzoned "MargGIFT City" address goes to zone not stated;
  - an override against an explicit SEZ address leaves it in SEZ and sends it to review;
  - an override against an outside pointer leaves it unplaced and sends it to review.
- **Expected live buckets after the post-r10c data release:**
  - DTA: 2 → 3 (adds 21281).
  - Zone not stated: 12 → 11 (22450 out, and 21281 goes straight to DTA).
  - SEZ-IFSC: 7, unchanged.
  - Verify each against a snapshot.
- **Before publishing:** check the original GujRERA page for 21281. Our stored fields carry no approval authority.
- **The official GujRERA register page is UNVERIFIED** (Third Eye, 2026-11-27): a direct fetch from this box times out.
  - The placement rests on the stored GujRERA address and reg_no, GIFTCL's own DTA building list (a primary source) and the NIUA/GIFTCL case study. That is enough for a labelled, source-cited placement.
  - Per Nash's no-bottleneck goal, this does NOT block the data release.
  - Ship it after r10c with a snapshot and rollback, then check the live bucket membership.
  - Re-check the register page whenever it becomes reachable.
