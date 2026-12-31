# Uttar Pradesh districts, 2026-11-27

- **Dataset:** same pinned NWDP national artifact (`district_nwic_shp.zip`, sha256 `0c8253fed246a2823c6b08cef25bb40a1cd388334a425f18826f0d598879c526`); licence and author-field notes as in `maharashtra-districts-evidence.md`.
- **Subset:** `python3 -I web/scripts/geo/state_district_subset.py <dir> 09 uttar_pradesh_district_nwic`, 75 features, geometry byte-identical 75/75. Zip sha256 `bfc3df51803fb8c33459679e8e8516e1011caeb0393cc3eaec8397eb2a2098ff`.
- **Build:** mapshaper 0.6.102, simplify 4% keep-shapes, clean, precision 0.0001; 75/75 kept.
- **Join:** 75/75 named; names as in the source (already current: Ayodhya, Prayagraj). No renames applied.
- **Count:** 75 outlines matches the commonly listed current count. Not cross-checked against an official government URL in this session (open item, not claimed).
- **Use:** orientation outlines on `/uttar-pradesh`, NOT a metric and NOT links. The 7 indexed city pages are dots. Noida and Greater Noida sit inside Gautam Buddha Nagar district.

Checked-by: Claude Opus 5.5 (automated: national sha256 = 2026-11-26 pin; subset byte-identical 75/75; mapshaper -clean kept 75/75; shipped sha256 in PROVENANCE.json; not a human review) 2026-11-27
