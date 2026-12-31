# states.json evidence note (draft 2026-11-26)

Source: National Water Data Portal (Govt of India, NWIC), dataset "State Boundary", author "Survey of India",
licence field "Other (Open)", resources last modified 2025-05-01; dataset page
https://nwdp.nwic.gov.in/dataset/state-boundary (CKAN package_show read 2026-11-26).
Artifact: state_NWIC_shp.zip, downloaded from https://nwdp.nwic.gov.in/dataset/dd960900-34cc-4486-a95c-83200d2f2c7b/resource/5b3daac8-0789-4138-a42f-6fee91482e86/download/state_nwic_shp.zip
(SHP resource; re-downloaded 2026-11-26 and digest matched), sha256 908a41f84a1561b03819b04f553e22321ae2f7609b0982668300f1ba7cf40481. Inner .prj: WGS_1984_India_NSF_LCC (EPSG:7755).
Contents: 36 features = 28 states + 8 union territories, incl. Ladakh separate from Jammu and Kashmir and the merged
Dadra and Nagar Haveli and Daman and Diu (post-2020 set). Extent after reprojection 68.18..97.41 E, 6.76..37.09 N,
i.e. India's official external boundary (render: states-render-2026-11-26.png).
Join: by the file's stcode (LGD/Census code) to web/lib/state-codes.ts; source names kept as src_name (they carry
typos: "Arunanchal Pradesh", "Andaman & Nicobar Island", "Dadra & Nagar Havelli and Daman & Diu").
Built file: states.json, 36 features, sha256 77d18b5370669cb399482adc543e192671b6165fc3f5dc4121db169734c1125b (mapshaper 0.6.102: -proj wgs84 -simplify 1.5% keep-shapes -clean,
precision 0.0001; 16 self-intersections repaired by simplify; 923,288 -> 13,091 vertices).
Checks run: 36/36 codes map to Atlas's canonical list once (tests/unit/state-codes.test.ts); 36/36 click URLs /{slug}
returned HTTP 200 live on 2026-11-26.
Not covered: districts (the NWDP district set lists 733 and predates Vav-Tharad; not used here).

States ship on this checked receipt (deploy/launch_check.sh check 4); districts still need a human Reviewed-by line.
Checked-by: Claude Opus 5.5 (automated code/URL/topology checks + render inspection; not a human review) 2026-11-26
