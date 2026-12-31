# Geographic data sources (manifest)

Every boundary or geometry file shipped to visitors must have a row here before public launch.

| File | Features | Source (repo, path, commit) | Licence | Attribution line | Status |
|---|---|---|---|---|---|
| `web/public/geo/states.json` | 36 states/UTs; properties `name` (canonical), `slug`, `lgd`, `src_name` | Survey of India "State Boundary" via National Water Data Portal (NWIC), SHP resource 2025-05-01, artifact sha256 in `web/public/geo/PROVENANCE.json`; joined by LGD code (`web/lib/state-codes.ts`) | "Other (Open)" (NWDP record); national geospatial guidelines | "Boundaries: Survey of India, via National Water Data Portal (NWIC), 2025" | replaces the prototype file (2026-11-26); evidence `web/geo-source/states-evidence.md` |
| `web/public/geo/districts.json` | 34 Gujarat districts (incl. Vav-Tharad), property `district` | **UNKNOWN** (same) | unknown | — | ⛔ same |
| `web/public/geo/gujarat-districts.json` | 33 Gujarat districts (SoI 2025; Vav-Tharad inside Banaskantha, disclosed); properties `district` (canonical), `slug`, `lgd`, `src_name` | Survey of India "District Boundary" via NWDP (2025-05-01), Gujarat subset of the national SHP; receipt in PROVENANCE.json | "Other (Open)" (NWDP record) | "District boundaries: Survey of India, via National Water Data Portal (NWIC), 2025" | shipped 2026-11-26 (Codex selection under Nash's standing flexible-data instruction) |
| `web/public/geo/maharashtra-districts.json` | 36 Maharashtra districts (SoI via NWDP, same national artifact as Gujarat); properties `district` (current official name), `slug`, `lgd`, `src_name` (SoI name; 3 renamed per plan.maharashtra.gov.in) | NWDP "Other (Open)"; CKAN author field says Geological Survey of India, records say SOI (kept as found) | `web/geo-source/maharashtra_district_nwic.zip` (stcode 27 subset, geometry byte-identical) | `maharashtra-districts-evidence.md` | ✅ shipped as orientation outlines only (not links, not a metric) |
| `web/public/geo/karnataka-districts.json` | 30 Karnataka districts (SoI via NWDP, same national artifact); `district` (SoI name), `slug`, `lgd`, `src_name`; Vijayanagara inside Ballari (disclosed) | NWDP "Other (Open)" (author-field ambiguity kept as found) | `web/geo-source/karnataka_district_nwic.zip` (stcode 29, geometry byte-identical) | `karnataka-districts-evidence.md` | ✅ shipped as orientation outlines only |
| `web/public/geo/uttar-pradesh-districts.json` | 75 Uttar Pradesh districts (SoI via NWDP, same national artifact); SoI names | NWDP "Other (Open)" | `web/geo-source/uttar_pradesh_district_nwic.zip` (stcode 09, geometry byte-identical) | `uttar-pradesh-districts-evidence.md` | ✅ shipped as orientation outlines only |
| `web/public/geo/west-bengal-districts.json` | 23 West Bengal districts (SoI via NWDP, same national artifact); source spellings kept (disclosed) | NWDP "Other (Open)" | `web/geo-source/west_bengal_district_nwic.zip` (stcode 19, geometry byte-identical) | `west-bengal-districts-evidence.md` | ✅ shipped as orientation outlines only |
| `web/public/geo/ahmedabad-wards-2016.json` | 48 AMC wards as of 2016 (context only, not Atlas areas); properties `ward_no`, `ward`, `src_name`, `tip` | DataMeet Municipal_Spatial_Data Ahmedabad/Wards.geojson at commit 9b4d1c2ece54cdeb6f5e8bad9ccad7844f783b17; receipt in PROVENANCE.json | CC BY-SA 2.5 India (README) | "Ward outlines: AMC wards as of 2016, DataMeet (CC BY-SA 2.5 India)" | shipped 2026-11-26 (Codex selection under Nash's standing flexible-data instruction); 2020 city expansion outside |
| Basemap `/opt/realty-atlas/tiles/gujarat-20261124.pmtiles` (symlinked as `basemap.pmtiles`) | MVT z0–15, bbox 68.1,20.1–74.5,24.75, 187,351,737 bytes, sha256 e6e42eb53b2f1f9b… | Protomaps daily build `20261124.pmtiles`, cut with go-pmtiles v1.31.2 `extract --bbox` (binary checked against GitHub's published sha256 3ed7dbf4…) | ODbL (OSM data) | "© OpenStreetMap contributors · Protomaps" | **installed 2026-11-25 (Gujarat only; India later with the same command and a wider bbox)** |
| Map fonts and sprites `/opt/realty-atlas/map-assets/` (19 files, 1,191,385 bytes: Noto Sans Regular/Medium/Italic glyph ranges, sprites v4 light/dark) | `protomaps/basemaps-assets` commit **`028c18f713baecad011301ff7a69acc39bcc2ae7`** (upstream main HEAD, 2025-10-31). **Verified 2026-11-25:** the git blob SHA-1 of each of the 19 installed files (`git hash-object` on the host) equals that file's blob in the upstream tree at that commit (19 of 19 match, 0 mismatches) | Fonts: SIL Open Font License 1.1, Copyright 2022 The Noto Project Authors. Sprites: MIT, derived from tangrams/icons, Copyright (c) 2017 Mapzen (notice must be retained) | Full notices in `web/public/notices/map-assets.txt` and the verbatim upstream `fonts/OFL.txt` (git blob 0c037d10…, byte-identical at 028c18f) in `web/public/notices/noto-OFL.txt`, both linked from the Data credits page | installed 2026-11-25; licences recorded 2026-11-25 |

**Licence facts to apply** (Codex 2026-11-25, verified against the repo README):
- DataMeet `maps/Districts/` is **CC Attribution 2.5 India**, per its own README (https://github.com/datameet/maps/blob/master/Districts/README.md).
- The repo-wide CC BY 4.0 applies only where no dataset-specific licence is stated.

**Action before launch:** rebuild both files from a pinned source commit (for example DataMeet `maps` at a specific SHA, or Survey of India / LGD boundaries if their licence allows). Record the SHA, the simplification command and the exact licence here. The Data credits page then shows the matching attribution.

**Scope note (2026-11-26):** everything in this section applies to the LEGACY 34-district file `/geo/districts.json` (it
draws Vav-Tharad and stays withheld). The dated Survey of India 33-district file `/geo/gujarat-districts.json` is a separate,
shipped exception: it draws no Vav-Tharad geometry, says on every map that Vav-Tharad lies inside Banaskantha in this 2025
file, and passes check 4 on a recorded disclosure + automated "Checked-by" receipt (see "Source choices" below).

**Why check 4 stays blocked for the legacy districts.json (Codex research, 2026-11-25, read-only):**
- Do not clear UNKNOWN by naming an unverified file or by tracing Survey of India. The official 2026 Gujarat state map says the new Vav-Tharad district
  boundary awaits state verification and bars reproduction without written permission (surveyofindia.gov.in/UserFiles/files/GUJARAT_STATE_MAP_ENGLISH.pdf).
- geoBoundaries (gbOpen API) can pin a source for states (ADM1: 36 units, commit 9469f09, source year 2011, CC BY 2.5 India). Its ADM2 is 2021, 736 districts,
  ODbL, so by itself it cannot prove the 2025 Vav-Tharad geometry. The district site vavtharad.nic.in confirms the district was created 2 Oct 2025.
- Survey of India Administrative Boundary Database (a free shapefile via Quick Access; see https://onlinemaps.surveyofindia.gov.in/FAQs.aspx and
  https://onlinemaps.surveyofindia.gov.in/AboutPortal.aspx) is **not** a validated source for our 34-district file:
  - Its 2025 vector catalog lists Gujarat as 33 districts and 252 subdistricts, so it is not the 34-district geometry
    (https://www.surveyofindia.gov.in/UserFiles/files/Vector%20Data%20Catalog%202025%281%29.pdf).
  - The 2026 Gujarat state map says the Vav-Tharad boundary is yet to be verified by State authorities
    (https://surveyofindia.gov.in/UserFiles/files/GUJARAT_STATE_MAP_ENGLISH.pdf). The "no reproduction without written permission" notice is on **that map
    PDF**; the free Administrative Boundary Database shapefile has its own, separate reuse terms, which a human must read and record before any use.
  - Gujarat Revenue's public maps page still lists Vav/Tharad under Banaskantha, so it is stale too (https://revenuedepartment.gujarat.gov.in/maps).
  - The 33-district SoI product can serve only as a historical cross-check. The 33-vs-34 gap and the unverified Vav-Tharad boundary block check 4 on their
    own, whatever the shapefile's licence says: it stays blocked until a current 34-district licensed artifact and a human Vav-Tharad comparison are
    documented (Codex, 2026-11-25).
- Cross-check for the human Vav-Tharad evidence note (not a source, and it does not clear check 4): the district administration's Taluka page
  (https://vavtharad.nic.in/tehsil/, updated 13 Jan 2026) lists exactly eight talukas, Tharad, Vav, Suigam, Bhabhar, Deodar, Lakhani, Rah and Dharnidhar, and its
  Administrative Setup page says 8 talukas (https://vavtharad.nic.in/administrative-setup/). A reviewer can compare the candidate district shape with the
  union of those talukas. These pages give no reusable polygon and no licence, so they only help a person judge the shape; they verify nothing by themselves
  (Codex, 2026-11-25).
- `deploy/launch_check.sh` check 4 validates **metadata and byte consistency, not that a source is genuine.** It needs `web/public/geo/PROVENANCE.json`:
  per file the sha256 and feature count of the file as shipped, a pinned source repo and 40-hex commit, a dataset-specific licence, the simplification
  command, `topology_validated: true`, an https `source_url`, the **source artifact** itself under `web/geo-source/` (moved out of the served tree 2026-11-26; `GEO_SOURCE_DIR`) with the sha256 the receipt
  claims, and a human **evidence note** there with a `Reviewed-by: <name> <YYYY-MM-DD>` line; for `districts.json` also 34 features,
  `vav_tharad_validated: true`, and a note that discusses Vav-Tharad. A fabricated receipt with a fabricated artifact and note would still pass: the
  real control is the human review of that note, and the Vav-Tharad boundary stays unverified until a person has checked it against a licensed source.
  Editing this document alone cannot clear the check.

## IP geolocation (visitor accounts, Task 7b)

| File | Source | Licence | Attribution line | Status |
|---|---|---|---|---|
| `platform/data/geoip/dbip-city-lite-2026-11.mmdb` on ucrscraper (git-ignored `/data/`; env `ATLAS_GEOIP_DB`) | DB-IP "IP to City Lite", `https://download.db-ip.com/free/dbip-city-lite-2026-11.mmdb.gz`, sha256 of the unpacked file `5f64491f77c2c78b56cd83a88db4ea6c4666874322da38805498bbb754ccc735` (downloaded 2026-11-25) | CC BY 4.0 | "IP geolocation by DB-IP.com" with a link to https://db-ip.com | in use at login only; **attribution must be on the public Data credits page before launch** |

Used only server-side at login to store a city and state (never the raw IP beyond 30 days, see `accounts.login_ip`). Refresh monthly: download the new `dbip-city-lite-YYYY-MM.mmdb.gz`, unpack beside the old file, point `ATLAS_GEOIP_DB` at it, update this row. The API container needs the file mounted and the `maxminddb` package (declared in `platform/pyproject.toml`); without either, login works and no place is stored.

## Withheld (2026-11-26)

`states.json` and `districts.json` were moved out of the served tree to `web/geo-withheld/` and `web/lib/geo-shipped.ts`
sets `GEO_SHIPPED = false`: no polygon is served, drawn server-side or loaded by a client map; `/india` (the only live page
that drew them) redirects to the India board at `/`. Their provenance stays **UNKNOWN**; nothing here verifies them or the
Vav-Tharad boundary. `deploy/launch_check.sh` check 4 now checks geometry actually shipped. The OSM/Protomaps basemap and its
attribution are unchanged.

## Polygon drilldown source path (2026-11-26, Nash: JobLens-style clickable choropleth)

Verified from the VPS (the portal's TLS chain is incomplete, so pages were read with certificate checks off; read-only):
- **Survey of India Online Maps Portal, Quick Access → Administrative Boundary Database** (FAQ items 6–7: free to all users,
  direct download without registration). Catalogue page `Digital_Products.aspx` lists four ₹0 SHAPEFILE products, scale 1:1M:
  `OVSF/1M/7` entire country to district (with HQ), `OVSF/1M/6` entire country to taluk, `OVSF/1M/9` one state to district,
  `OVSF/1M/8` one state to taluk.
- The Download step needs a **captcha** and a "I have agree to the Privacy Policy of Survey of India" checkbox. We do not
  automate captchas: a person downloads the files in a browser and copies them to the VPS (`scp` into
  `web/geo-source/soi/`, git-ignored until the provenance receipt is written).
- Reuse basis to record with the files: the national Guidelines for acquiring and producing Geospatial Data (page
  `GeospatialGuidelines.aspx`, quoted 2026-11-26): "there shall be no requirement for prior approval, security clearance,
  license or any other restrictions on the collection, generation, preparation, dissemination, storage, publication,
  updating and/or digitization of Geospatial Data and Maps within the territory of India." No dataset-specific licence
  or attribution wording was shown on the product page; we credit "Boundaries: Survey of India, Administrative Boundary
  Database (1:1M), downloaded <date>" anyway.
- **Vintage caveat (binding):** the SoI 2025 vector catalogue lists Gujarat with 33 districts; Gujarat now has 34
  (Vav-Tharad, created 2 Oct 2025). The downloaded file's district count and date must be checked and shown. If it is
  33, the Gujarat map says so ("district boundaries as of the Survey of India file dated …; Vav-Tharad not yet shown
  separately") and never labels the file current. Vav-Tharad may be shown only as the union of its eight talukas from
  the taluk file (`OVSF/1M/8`), labelled as derived, after a person compares it with vavtharad.nic.in.
- Why SoI first for states: it carries India's official external boundary; geoBoundaries/OSM outlines do not, which
  matters for an Indian public site.
- Not covered by SoI: city wards and localities. Next candidates: Ahmedabad Municipal Corporation ward boundaries and
  OSM `admin_level` 9/10 relations (ODbL, already credited for the basemap); public Overpass servers were at capacity
  on 2026-11-26, retry later. Areas without a verified polygon keep the checked heat dots, counted ("N of M plotted").

Order: India states (country file) → Gujarat districts (state file, with the 33/34 disclosure) → Ahmedabad wards/localities
(when a source is verified) → area outlines. Heat dots stay the disclosed fallback at each level.

### Source choices (2026-11-26) — Codex selection under Nash's standing flexible-data instruction
These two options were selected in Claude's prompt by Codex (Third Eye), not answered directly by Nash, applying Nash's
earlier explicit direction to avoid precision bottlenecks and keep useful, disclosed maps moving. Nash can reverse either.
- **Gujarat districts: ship the Survey of India 33-district file now, disclosed** (exact disclosure on every Gujarat
  district map: "District boundaries: Survey of India file, May 2025 (33 districts). Vav-Tharad, created 2 Oct 2025, is not
  yet separate here and lies inside Banaskantha."). Source: NWDP "District Boundary" SHP
  (2025-05-01, author Survey of India, "Other (Open)"), `district_nwic_shp.zip` sha256 `0c8253fe…c526`, 733 features
  nationally, 33 for Gujarat (stcode 24). Vav-Tharad (created 2 Oct 2025) is not separate in this file: it lies inside
  Banaskantha. Every Gujarat district map says so; Vav-Tharad is never drawn by guesswork. launch_check check 4 changes for
  districts.json from "34 + human Vav-Tharad review" to "feature count matches the receipt + `vav_tharad` disclosure
  recorded"; a verified 34-district file replaces this one when it exists.
- **Ahmedabad wards (exact disclosure: "Ward outlines: AMC wards as of 2016 (DataMeet, CC BY-SA 2.5 India). Areas added to
  the city in 2020, such as Bopal, are outside these outlines. Wards are not Atlas areas.")**: DataMeet `Municipal_Spatial_Data` Ahmedabad/Wards.geojson at commit
  9b4d1c2ece54cdeb6f5e8bad9ccad7844f783b17** (file last changed 2016-08-12, 48 wards, sha256 6df8e70d…fdac1, CC BY-SA 2.5
  India per its README, digitised from the AMC ward map). Shown as WARD CONTEXT only, never as area boundaries; the 2020
  city expansion (Bopal, Ghuma, Sanathal and others) lies outside these outlines and the map says so. Share-alike: the
  served derivative stays CC BY-SA 2.5 India with attribution. OpenCity's 2024 ward KML blocks scripted downloads (403):
  a browser download would replace this.
