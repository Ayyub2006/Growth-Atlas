# gujarat-districts.json evidence note (2026-11-26)

Source: National Water Data Portal (Govt of India, NWIC), dataset "District Boundary", author/src_agency "Survey of India (SOI)",
licence field "Other (Open)", resources last modified 2025-05-01. National artifact: https://nwdp.nwic.gov.in/dataset/6c1af675-1dec-4927-882c-c1ba9d73f76b/resource/afc566a0-b3ff-4562-af8d-4f0a908670f7/download/district_nwic_shp.zip
(733 features, sha256 0c8253fed246a2823c6b08cef25bb40a1cd388334a425f18826f0d598879c526, downloaded 2026-11-26).
Pinned artifact here: gujarat_district_nwic.zip = the national file filtered to stcode 24 (mapshaper -filter 'stcode=="24"',
geometry unchanged, original .prj WGS_1984_India_NSF_LCC), sha256 c333f581108a0b7cd2580de48b665ec3e90618d6319e36d5f0073e11f2744e7a, 33 features.
Built file: gujarat-districts.json, 33 features, sha256 2feb50121051764ce3f23d669deca506444c0ef6dac925d025e739a90cea2278 (-proj wgs84 -simplify 4% keep-shapes -clean, precision 0.0001).
Join: by LGD dtcode to web/lib/district-codes.ts; source spellings kept as src_name ("Ahmadabad", "Banas Kantha", "Kachchh" ...).
Vintage disclosure (shown on every map using this file): Gujarat has 34 districts since 2 Oct 2025; this file has 33.
Vav-Tharad is not separate and lies inside Banaskantha. Not used: the OSM Vav-Tharad relation R19969313 (2025-12-17),
whose area (~4,603 km2) is ~26% below the district's published 6,257 km2 (vavtharad.nic.in), per Codex's check.
Choice made by Codex (Third Eye) under Nash's standing flexible-data instruction (docs/platform/GEO_SOURCES.md).
Checked-by: Claude Opus 5.5 (code join 33/33, topology clean, disclosure wired; not a human review) 2026-11-26
