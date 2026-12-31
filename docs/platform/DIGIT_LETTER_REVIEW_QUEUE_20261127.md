# Digit-letter split: net effect and review queue (2026-11-27)

Correction to DIGIT_LETTER_SPLIT_AUDIT_20261127.md: the "+136" there is GROSS none->one recovery. Net matched change for the three
markets that had no cross-area leakage (single-area matches, before -> after the split):

| market | none->one | amb->one | one->ambiguous | one->none | NET |
|---|---|---|---|---|---|
| Gandhinagar | +47 | 0 | -3 | 0 | **+44** |
| Vadodara | +72 | +2 | -5 | -4 | **+65** |
| Rajkot | +17 | +1 | -4 | 0 | **+14** |
| total | +136 | +3 | -12 | -4 | **+123** |

Gross gain 139, regressions 16, **net +123 matched projects**. Source addresses of all 16 regressions (reviewed one by one):

**12 one->ambiguous: the address names two areas, so the old single placement was a guess. They go to review, which is correct.**
- Gandhinagar: `DTP SCHEME 24RANDHEJA PETHAPUR`; `TP No:-1, FP-103Koba Raysan`; `TP NO.01KOBA-RAYSAN`
- Vadodara: `Near Cloud 9Talsat-Chapad Road`; `NEAR NILAMBER 1BHAYLI GOTRI ROAD`; `NEAR TAKSH GALAXY MALL, WAGHODIA CROSSING NH-8ANKHOL`; `RS NO 474/1 ... 477/2GORWA ANKODIA TP 1`; `TP NO.42KAPURAI,PRATAPNAGAR,VADODARA-390004`
- Rajkot: `MADHAPAR 27JAMNAGAR ROAD`; `KANGASHIYALI SURVEY NO 88 P 31GONDAL ROAD`; `TP 17 MUNJKA FP 95KALAWAD ROAD`; `PLOT NO 32 TO 34MAVDI MAIN ROAD ... MAVDI BYPASS`

**4 one->none (Vadodara): the split now lets the multi-area road exclusions apply (the old digit-join hid them), so they stop placing.**
- `Nr Oakwood TP 1Vasna Bhayli Road Vadodara` and `OPP. NILAMBER 1VASNA BHAYLI ROAD` (excluded: vasna bhayli road)
- `Courtyard Towers, Behind Lilleria 1038New Alkapuri, Gotri Sevasi Road` (excluded: new alkapuri, gotri sevasi road)
- `SHIVAAY HOSPICAREPHASE 2GOTRI SEVASI ROAD` (excluded: gotri sevasi road)
These are the exclusions working as designed; the earlier placements only happened because the join hid the road name.

Verdict: no real loss. The 16 are ambiguity or exclusion corrections. Still not applied: it needs the per-city flag (migration, publish/importer wiring).
