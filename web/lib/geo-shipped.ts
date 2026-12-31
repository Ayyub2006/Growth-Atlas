/** Boundary polygons ship per level, each on its own proof (docs/platform/GEO_SOURCES.md; deploy/launch_check.sh check 4).
 *  STATES: Survey of India state file via NWDP (2025), receipt in public/geo/PROVENANCE.json, served at /geo/states.json.
 *  DISTRICTS: /geo/gujarat-districts.json = Survey of India 2025 (33; Vav-Tharad inside Banaskantha, disclosed). The legacy
 *  34-district file stays withheld (web/geo-withheld/): Vav-Tharad has no verified licensed geometry.
 *  The OSM/Protomaps basemap is unaffected (its provenance is recorded). */
export const STATES_SHIPPED = true;
/** The LEGACY 34-district file (/geo/districts.json, draws Vav-Tharad, unverified): withheld. */
export const DISTRICTS_SHIPPED = false;
/** Boundary files actually served, each with a receipt (launch_check check 4). Map layers are gated by URL, never by kind,
 *  so an old caller of a withheld file never fetches it. gujarat-districts.json = SoI 2025, 33 districts, disclosed.
 *  maharashtra-districts.json = SoI via NWDP (same national artifact), 36 districts, 3 renamed (backlog 27).
 *  karnataka-districts.json = same artifact, stcode 29, 30 districts (Vijayanagara inside Ballari, disclosed).
 *  uttar-pradesh-districts.json = same artifact, stcode 09, 75 districts.
 *  west-bengal-districts.json = same artifact, stcode 19, 23 districts (source spellings kept, disclosed). */
export const SHIPPED_GEO_URLS: readonly string[] = ["/geo/states.json", "/geo/gujarat-districts.json", "/geo/ahmedabad-wards-2016.json", "/geo/maharashtra-districts.json", "/geo/karnataka-districts.json", "/geo/uttar-pradesh-districts.json", "/geo/west-bengal-districts.json"];
/** District-layer switch kept under its old name for the existing callers (previews, state page, explorers). */
export const GEO_SHIPPED = DISTRICTS_SHIPPED;
export const GUJARAT_BBOX: [number, number, number, number] = [68.1, 20.1, 74.5, 24.75];
