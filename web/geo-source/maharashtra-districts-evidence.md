# Maharashtra districts (backlog 27), 2026-11-27

- **Dataset:** NWDP "District Boundary", https://nwdp.nwic.gov.in/dataset/district-boundary.
  - CKAN `package_show`: license_id `other-open` ("Other (Open)", no licence URL), modified 2025-05-05.
  - The CKAN author field says "Geological Survey of India", while the records' `ds_name` / `src_agency` say Survey of India (SOI). This ambiguity is kept as found.
- **National artifact:** `district_nwic_shp.zip`, 733 features, sha256 `0c8253fed246a2823c6b08cef25bb40a1cd388334a425f18826f0d598879c526`.
  - This is the SAME artifact pinned for Gujarat on 2026-11-26.
  - Server HEAD Last-Modified is 2026-06-23. The server's TLS chain is incomplete, so it was fetched with `curl -k`; integrity is proven by the pinned hash.
- **Build:** `mapshaper 0.6.102 -filter "state === 'MH'" -proj wgs84 -simplify 4% keep-shapes -clean`, precision 0.0001. Output: 36 features, all retained (1 sliver removed).
- **Properties:** `district` (current official name), `slug`, `lgd` (dtcode), `src_name` (SoI name).
- **Renames:** per the Maharashtra Planning Department's 36-district list, https://plan.maharashtra.gov.in/en/36-districts/:
  - Ahmednagar → Ahilyanagar
  - Aurangabad → Chhatrapati Sambhajinagar
  - Osmanabad → Dharashiv
- **Use:** orientation outlines on `/maharashtra`. NOT a metric and NOT links: districts have no pages. City dots link to city pages.

Checked-by: Claude Opus 5.5 (automated: national zip sha256 = 2026-11-26 pin; subset geometry byte-identical 36/36; mapshaper -clean kept 36/36; 3 renames cross-checked with plan.maharashtra.gov.in; shipped sha256 in PROVENANCE.json; not a human review) 2026-11-27
