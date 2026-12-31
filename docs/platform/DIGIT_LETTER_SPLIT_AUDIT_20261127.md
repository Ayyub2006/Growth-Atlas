# Digit-to-letter split audit (2026-11-27)

Question: should register addresses that join a digit to a letter ("1282SECTOR 6", "TP SCHEME 28SARGASAN") be split before matching?
Method: offline, real GujRERA district addresses, each city's current gazetteer; compare `localities_in_address` with and without
`re.sub(r'(?<=\d)(?=[A-Za-z])', ' ', text)` (after the existing case-join split where the city is district-tagged).

| market | addresses | none→one | one→ambiguous | one→none | one→different one (leakage) |
|---|---|---|---|---|---|
| Gandhinagar | 1,685 | +47 | 3 | 0 | 0 |
| Vadodara | 2,949 | +72 | 5 | 4 | 0 |
| Rajkot | 2,001 | +17 | 4 | 0 | 0 |
| Ahmedabad | 4,882 | +33 | 12 | 0 | 1 |
| Surat | 2,684 | +38 | 20 | 15 | 19 |

Reading: it recovers real placements in every market, and for Gandhinagar, Vadodara and Rajkot it does so with no cross-area
leakage. Surat shows 19 projects moving from one area to a different one (for example Varachha → Mota Varachha), and
Ahmedabad moves one; those two stay unchanged. Ahmedabad also gains 12 ambiguities, which go to review.

Decision: NOT applied to the shared tokenizer. If applied, it must be a per-city option (a `split_digit_letter` flag on `city_district`,
a migration, publish and importer wiring) enabled for Gandhinagar, Vadodara and Rajkot only, after a review of their 12 new
one→ambiguous addresses. Expected gain: about 136 more matched projects across the three. Not a release blocker.
