# West Bengal districts, 2026-11-27

- **Dataset:** same pinned NWDP national artifact (sha256 `0c8253fed246a2823c6b08cef25bb40a1cd388334a425f18826f0d598879c526`); licence and author-field notes as in `maharashtra-districts-evidence.md`.
- **Subset:** `state_district_subset.py <dir> 19 west_bengal_district_nwic`, 23 features, geometry byte-identical 23/23. Zip sha256 `1b9999cf174a0e60c619bd326a6e7d9dccc7f82d7f08d1cf9650f3793df16108`.
- **Build:** mapshaper 0.6.102, simplify 4% keep-shapes, clean, precision 0.0001; 23/23 kept.
- **Join:** 23/23 named. `src_name` keeps the raw SoI spelling. `district` shows the official form for 8 exact aliases (per wb.gov.in/government-directories.aspx; Cooch Behar per its district site):
  - 24 Paraganas North → North 24 Parganas
  - 24 Paraganas South → South 24 Parganas
  - Dinajpur Dakshin → Dakshin Dinajpur
  - Dinajpur Uttar → Uttar Dinajpur
  - Medinipur East → Purba Medinipur
  - Medinipur West → Paschim Medinipur
  - Maldah → Malda
  - Coochbehar → Cooch Behar (the district administration's own English name, https://coochbehar.gov.in/about-district/; WB pages vary between CoochBihar and Cooch Bihar)
  The other 15 names are unchanged.
- **Count:** the file includes the 2017 districts: Kalimpong, Jhargram, Paschim Bardhaman and Purba Bardhaman.
- **Official cross-check (completed):** https://wb.gov.in/government-directories.aspx lists 23 districts, and https://iwd.wb.gov.in/State_Features?language=en says 23.
  - This was done by Third Eye (Codex) on 2026-11-27 through web search; a direct curl from this host returned empty pages (stated plainly).
  - Names match after the 8 aliases above. No count or vintage gap.
- **Use:** orientation outlines on `/west-bengal`, NOT a metric and NOT links.
  - The 4 indexed city pages are dots: Kolkata, Howrah, Bidhannagar (excluding Rajarhat), and New Town.
  - Their municipal limits are not drawn.

Checked-by: Claude Opus 5.5 (automated: national sha256 = 2026-11-26 pin; subset byte-identical 23/23; mapshaper -clean kept 23/23; shipped sha256 in PROVENANCE.json; not a human review) 2026-11-27
