# Karnataka districts, 2026-11-27

- **Dataset:** the same NWDP "District Boundary" dataset as Maharashtra.
  - National artifact `district_nwic_shp.zip`, sha256 `0c8253fed246a2823c6b08cef25bb40a1cd388334a425f18826f0d598879c526`, pinned on 2026-11-26.
  - Licence "Other (Open)". The CKAN author field says Geological Survey of India while the records say SOI; kept as found (see `maharashtra-districts-evidence.md`).
- **Subset:** `python3 -I web/scripts/geo/state_district_subset.py <dir> 29 karnataka_district_nwic`.
  - 30 features. Geometry is byte-identical to the national file, 30/30.
  - The same script reproduces the committed Maharashtra subset byte-for-byte.
  - Output: `karnataka_district_nwic.zip`, sha256 `7739fc3675306ec82bd1598ce7614d25f8d4c3231c55b62dd713794e0b123191`.
- **Build:** mapshaper 0.6.102 `-proj wgs84 -simplify 4% keep-shapes -clean`, precision 0.0001. 30/30 features kept.
- **Join:** 30/30 named. `district` = the SoI name (no renames applied), `lgd` = dtcode, `slug` derived from the name.
- **Disclosure (vintage):** the source has 30 outlines, but Karnataka now has 31 districts per the Revenue Department/KSDMA reports (https://revenue.karnataka.gov.in/uploads/media_to_upload1712739726.pdf). `Vijayanagara` is absent from the file and `Ballari` is present (checked 2026-11-27), so Vijayanagara lies inside the Ballari outline. The visible line on the map says "30 source district outlines; Vijayanagara is not separate here and remains within the Ballari outline".
- **Open check:** later official renames are not applied. Ramanagara's reported rename to Bengaluru South has not been verified from a government source; until it is, the SoI name stays.
- **Use:** orientation outlines on `/karnataka`. NOT a metric and NOT links. City dots link; NHB city-dot heat appears only where a common quarter exists.

Checked-by: Claude Opus 5.5 (automated: national sha256 = 2026-11-26 pin; subset byte-identical 30/30; mapshaper -clean kept 30/30; shipped sha256 in PROVENANCE.json; not a human review) 2026-11-27
