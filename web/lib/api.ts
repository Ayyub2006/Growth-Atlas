// Typed, server-side reader for the public API (platform/src/atlas_platform/api). The browser never
// sees API_URL; client components call same-origin /api/v1/* which the edge proxy routes.
export type Tier = "figure" | "range" | "coming_soon" | "updating";

export type PriceNumber = {
  value: number | null;
  low: number | null;
  high: number | null;
  tier: Tier;
  unit: string;
  measure: string;
  as_of: string | null;
  date_basis: string | null;
  indicative?: boolean;
  ptype: string | null;
  area_basis: string | null;
  /** Why a price is not shown (or how firm it is); see components/WhyStatus.tsx for the copy. */
  status_reasons?: string[];
};

export type IndexNumber = {
  value: number;
  unit: string;
  measure: "rbi_hpi" | "nhb_residex";
  base: string;
  period: string;
  as_of: string | null;
  provisional: boolean;
  yoy_pct: number | null;
  /** "published": the source states it. "derived_from_index": we computed it from index values. */
  yoy_basis?: "published" | "derived_from_index";
};

export type CountNumber = {
  value: number | null;
  count_kind: "projects" | "units";
  source_field: string;
  as_of: string | null;
  status: string;
  wording: string | null;
};

export type Supply = { projects: CountNumber; projects_future_completion: CountNumber };

export type CityGate = {
  city: string;
  localities_known: number;
  localities_range_or_better: number;
  share: number;
  gate_share: number;
  gate_passed: boolean;
  updating: boolean;
  computed_at: string;
};

export type LocalityCard = {
  slug: string;
  name: string;
  city: string;
  price: PriceNumber;
  evidence: "range" | "tracking";
  supply: Supply;
  /** source data date (freshness copy) */
  updated: string | null;
  /** when the page's published content last changed: the only sitemap lastmod */
  changed?: string | null;
  url: string;
};

export type DeclaredUnitPrice = {
  declared_unit_price_min: number | null;
  declared_unit_price_max: number | null;
  label: string;
  price_quality: string;
  bounds_swapped: boolean;
  quality_note?: string;
};

export type ProjectBrief = {
  entity_id: number;
  name: string;
  reg_no: string | null;
  ptype: string | null;
  start_date: string | null;
  completion_date: string | null;
  declared_unit_price: DeclaredUnitPrice;
};

export type SeriesPoint = IndexNumber & { scope: "city" | "india" };
export type YearCount = { key: number | string; projects: number };

export type LocalityPage = LocalityCard & {
  price_by_type?: Record<"flat" | "house" | "plot", PriceNumber>;
  state: string;
  rera_as_of: string | null;
  price_as_of: string | null;
  city_gate: CityGate | null;
  series: SeriesPoint[];
  supply_by_start_year: YearCount[];
  supply_by_completion_year: YearCount[];
  types: YearCount[];
  new_projects: ProjectBrief[];
};

export type ProjectPage = ProjectBrief & {
  address: string | null;
  district: string | null;
  taluka: string | null;
  pin_code: string | null;
  city: string | null;
  locality_slug: string | null;
  milestones: { date: string; label: string; source: string }[];
};

export type CityPoint = IndexNumber & { city: string; state: string | null };
export type IndiaSummary = {
  all_india_index: IndexNumber[];
  rera_projects: CountNumber;
  export_coverage: { rows: number; site_reported: number | null; as_of: string | null; unmatched_district_rows: number } | null;
  covered_states: number;
};
export type DistrictRow = {
  district: string;
  projects_total: number | null;
  projects_future_completion: number | null;
  status: string;
  count_kind: string;
  source_field: string;
  wording: string;
};
export type StateDistricts = { state: string; districts: DistrictRow[]; export_coverage: IndiaSummary["export_coverage"] };
export type StateCities = { state: string; cities: { city: string; indices: IndexNumber[]; price: PriceNumber }[] };
export type CityLocalities = { city: string | null; type: string; localities: LocalityCard[]; city_gate: CityGate | null };
export type MarketCard = {
  listing_type: "sale" | "rent";
  segment: "residential" | "commercial";
  ptype: string;
  area_basis: string;
  price_unit: "total" | "per_sqft" | "per_month" | "per_sqft_per_month";
  tier: string;
  low: number | null;
  high: number | null;
  typical_low: number | null;
  typical_high: number | null;
  n_listings: number | null;
  confidence: "indicative" | "corroborated" | null;
  price_as_of: string | null;
  date_basis: string | null;
  wide_spread: boolean;
};
export type AreaMarket = { slug: string; name: string; sale: MarketCard | null; rent: MarketCard | null };
export type MarketPage = { level: "city" | "locality"; slug: string; name: string | null; city?: string | null; state: string | null; cards: MarketCard[];
  /** city pages: area-level range counts and each area's flat buy / rent range */
  area_ranges?: { ranges: number; areas: number }; areas?: AreaMarket[] };
export type MarketCities = { listing_type: string; segment: string; ptype: string; price_unit: string; cities: (MarketCard & { city: string; state: string | null })[] };
export type SearchResult = { type: "country" | "state" | "city" | "locality"; name: string; url: string };

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const REVALIDATE_S = 30;

export class ApiUnavailable extends Error {}

/** null = the API says 404; anything else that is not 200 is ApiUnavailable (a 5xx page, not a 404). */
// An API container restart during a deploy leaves a ~1 s gap (2026-11-26: one 500 on /gujarat/surat at the api swap).
// Bounded retry on a refused connection or a gateway status only; a longer outage still throws (500 page, no stale data).
const RETRY_DELAYS_MS = [250, 600];
const FETCH_TIMEOUT_MS = 8000;
const GATEWAY = new Set([502, 503, 504]);
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** `noStore`: user-typed queries (search) must not create one Next data-cache entry per distinct input. */
export async function apiGet<T>(path: string, opts: { noStore?: boolean } = {}): Promise<T | null> {
  let res: Response | null = null;
  for (let attempt = 0; ; attempt++) {
    try {
      // a per-attempt signal also opts the request out of React's per-render fetch memoization, so a retry really re-fetches
      res = await fetch(`${API_URL}/api/v1${path}`, { ...(opts.noStore ? { cache: "no-store" as const } : { next: { revalidate: REVALIDATE_S } }), signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
      if (!GATEWAY.has(res.status) || attempt >= RETRY_DELAYS_MS.length) break;
    } catch {
      if (attempt >= RETRY_DELAYS_MS.length) throw new ApiUnavailable("api unreachable");
    }
    await pause(RETRY_DELAYS_MS[attempt]);
  }
  if (res.status === 404) return null;
  if (!res.ok) throw new ApiUnavailable(`api ${res.status}`);
  return (await res.json()) as T;
}

export const getSummary = () => apiGet<IndiaSummary>("/india/summary");
/** What MacPc collected about one builder (website and group, past and planned projects, mentions); empty parts when nothing was delivered. */
export const getDeveloperResearch = (id: string, district: string) =>
  apiGet<import("@/components/atlas/developer/DeveloperProfile").Research>(`/developers/research?id=${encodeURIComponent(id)}&district=${encodeURIComponent(district)}`);
export const getCities = (measure: "rbi_hpi" | "nhb_residex") =>
  apiGet<{ measure: string; cities: CityPoint[] }>(`/india/cities?measure=${measure}`);
export const getCoverage = () =>
  apiGet<{ states: { state: string; measured: boolean; deep_data: boolean }[] }>("/india/coverage");
export const getDistricts = (state: string) => apiGet<StateDistricts>(`/states/${encodeURIComponent(state)}/districts`);
/** Every city with published areas, read from the data (no per-city list in the web app). */
export const getAreaCities = () => apiGet<{ cities: { state: string; state_name: string; city: string; slug: string; areas: number }[] }>("/registry/area-cities");
export const getStateCities = (state: string) => apiGet<StateCities>(`/states/${encodeURIComponent(state)}/cities`);
export const getCityLocalities = (city: string, type: "flat" | "house" | "plot" = "flat") =>
  apiGet<CityLocalities>(`/cities/${encodeURIComponent(city)}/localities?sort=projects${type === "flat" ? "" : `&type=${type}`}`);
export const getLocality = (slug: string, city?: string) =>
  apiGet<LocalityPage>(`/localities/${encodeURIComponent(slug)}${city ? `?city=${encodeURIComponent(city)}` : ""}`);
export const getProject = (id: string) => apiGet<ProjectPage>(`/projects/${encodeURIComponent(id)}`);

export const getMarketCities = (listing: "sale" | "rent", segment: "residential" | "commercial" = "residential", ptype = "flat") =>
  apiGet<MarketCities>(`/market/cities?listing_type=${listing}&segment=${segment}&ptype=${ptype}`);
export type DistrictSupply = { district: string; projects_total: number; matched_to_areas: number; supply_by_start_year: YearCount[]; supply_by_completion_year: YearCount[]; types: YearCount[]; as_of: string | null; count_kind: "projects" };
export const getDistrictSupply = (district: string) => apiGet<DistrictSupply>(`/districts/${encodeURIComponent(district)}/supply`);
export type AreaGrowth = { city: string; now: number; areas: { slug: string; total: number; future_completion: number; started: Record<"1" | "3" | "5", number>; before: Record<"1" | "3" | "5", number> }[]; as_of: string | null; count_kind: "projects" };
export const getAreaGrowth = (city: string) => apiGet<AreaGrowth>(`/cities/${encodeURIComponent(city)}/area-growth`);
export type ProjectProfile = {
  city: string; now: number; as_of: string | null; count_kind: "projects"; build_time_kind: string;
  areas: { slug: string; projects: number; started_3y: number; median_build_months: number | null; units: number | null; unit_projects: number | null;
    declared_price: { min: number; max: number; projects: number } | null;
    booking: { booked: number; units: number; reporting_projects: number; not_reporting_projects: number } | null }[];
  build_time_by_start_year: { year: number; projects: number; median_months: number }[];
};
export type AreaPsf = { city: string; unit: "inr_per_sqft"; note: string; areas: { slug: string; carpet?: { per_sqft: number; n_listings: number; as_of: string | null }; super_built_up?: { per_sqft: number; n_listings: number; as_of: string | null } }[] };
export const getAreaPsf = (city: string) => apiGet<AreaPsf>(`/cities/${encodeURIComponent(city)}/area-psf`);
export const getProjectProfile = (city: string) => apiGet<ProjectProfile>(`/cities/${encodeURIComponent(city)}/project-profile`);
export const getCityMarket = (city: string) => apiGet<MarketPage>(`/cities/${encodeURIComponent(city)}/market`);
export const getLocalityMarket = (slug: string, city?: string) =>
  apiGet<MarketPage>(`/localities/${encodeURIComponent(slug)}/market${city ? `?city=${encodeURIComponent(city)}` : ""}`);

export type StateStats = {
  state: string;
  type_mix: { city: string; listing_type: "sale" | "rent"; segment: "residential" | "commercial"; ptype: string; n: number }[];
  bhk_mix: { city: string; listing_type: "sale" | "rent"; bhk: string; n: number }[];
  completion_years: { year: number; n: number }[];
  min_group: number;
  /** published price ranges: total, with a typical band, split by level, and distinct cities with a city range */
  ranges?: { total: number; typical: number; city: number; area: number; cities: number };
  /** every distinct listing identity by type; usable = feeds the ranges */
  listings?: { listing_type: "sale" | "rent"; segment: "residential" | "commercial"; n: number; usable: number }[];
  /** exact usable listings per city (tiers A/B/C, every type) */
  city_totals?: { city: string; n: number; usable: number }[];
  /** government land-rate coverage: context only, never a market price */
  jantri?: { rows: number; villages: number; districts: number; as_of: string | null } | null;
};
export type IndexSeries = { measure: string; level: "country" | "city"; name: string | null; points: IndexNumber[] };
export const getIndexSeries = (measure: "rbi_hpi" | "nhb_residex", level: "country" | "city" = "country", name?: string) =>
  apiGet<IndexSeries>(`/india/series?measure=${measure}&level=${level}${name ? `&name=${encodeURIComponent(name)}` : ""}`);
export const getStateStats = (state: string) => apiGet<StateStats>(`/states/${encodeURIComponent(state)}/stats`);

/** Units declared in GujRERA filings. Unknown scope = empty lists and null coverage (never zero). */
export type UnitClass = "residential" | "commercial" | "mixed" | "other" | "plot";
export type UnitSupply = {
  level: "district" | "locality"; scope: string; collected_through: string | null; low_coverage: boolean | null;
  coverage: { projects_with_units: number; registry_projects: number; placed_projects: number } | { projects: number } | null;
  mix: { unit_class: UnitClass; projects: number; units: number }[];
  due: { year: number; units: number; projects: number }[];
  booking: { projects_valid: number; projects_zero: number; projects_over: number; projects_none: number; booked: number; total: number; share: number | null } | null;
};
export const getUnitSupply = (level: "district" | "locality", scope: string) =>
  apiGet<UnitSupply>(`/supply/units/${level}/${scope.split("/").map(encodeURIComponent).join("/")}`);
export type PlanningNotice = { source: string; url: string; file_name: string; scheme: string | null; observed_at: string | null };
export const getPlanningNotices = (city: string) => apiGet<{ items: PlanningNotice[] }>(`/context/planning-notices?city=${encodeURIComponent(city)}`);

/** Asking-price bands by BHK (flats, houses); limited = 2-4 listings (observed min-max only). Unknown scope = empty. */
export type BhkBand = { bhk: string; n_listings: number; limited: boolean; low: number; high: number; typical_low: number | null; typical_high: number | null; price_as_of: string | null };
export type BhkBands = { level: "city" | "locality"; scope: string; as_of: string | null; sale: Record<string, BhkBand[]>; rent: Record<string, BhkBand[]> };
export const getBhk = (level: "city" | "locality", scope: string) =>
  apiGet<BhkBands>(`/bhk/${level}/${scope.split("/").map(encodeURIComponent).join("/")}`);
export type AskingRow = { source_platform: string; state: string; city: string; transaction_type: "Sale" | "Rent"; property_type: string; sub_type: string; bedrooms: string; as_of: string; n: number; price_p10: number | string; price_median: number | string; price_p90: number | string; drop_id: string };
export type AskingCoverage = { source_platform: string; transaction_type: string; as_of: string | null; rows_total: number; rows_used: number; rows_out_of_bounds: number; rows_invalid: number };
export type CityAskingData = { id: string; title: string; as_of: string | null; caveats: string | null; rows: AskingRow[]; coverage: AskingCoverage[] };
/** Every city's rows for the cross-city comparison. The API caps a page at 1,000 rows, so the dataset is read page by page (offset), at most 6 pages. */
export async function getAllCityAsking(): Promise<CityAskingData | null> {
  const first = await apiGet<CityAskingData & { total?: number }>(`/datasets/city_listing_summary?limit=1000&offset=0`);
  if (!first) return null;
  const rows = [...first.rows];
  for (let off = 1000; off < Math.min(first.total ?? 0, 6000); off += 1000) {
    const next = await apiGet<CityAskingData>(`/datasets/city_listing_summary?limit=1000&offset=${off}`);
    if (!next) break;
    rows.push(...next.rows);
  }
  return { ...first, rows };
}
export const getCityAsking = (state: string, city: string) => apiGet<CityAskingData>(`/datasets/city_listing_summary?state=${encodeURIComponent(state)}&city=${encodeURIComponent(city)}`);
/** Aggregates of a city's source listings (price per sq ft, size, localities, seller / resale / furnishing mix). Aggregates only; one source and capture day per row. */
export type DetailSize = { source_platform: string; transaction_type: "Sale" | "Rent"; property_type: string; sub_type: string; bedrooms: string; as_of: string; n: number; area_p10: number; area_median: number; area_p90: number; psf_p10: number; psf_median: number; psf_p90: number };
export type DetailLocality = { source_platform: string; transaction_type: "Sale" | "Rent"; locality_key: string; locality: string; as_of: string; n: number; psf_p10: number; psf_median: number; psf_p90: number; price_median: number; area_median: number; lat: number | null; lon: number | null; geo_n: number; total_localities: number };
export type DetailFacet = { source_platform: string; transaction_type: "Sale" | "Rent"; scope: string; facet: string; value: string; as_of: string; n: number; price_median: number; psf_median: number | null };
export type CityDetail = { size: DetailSize[]; localities: DetailLocality[]; facets: DetailFacet[]; note?: string };
export const getCityListingDetail = (state: string, city: string) => apiGet<CityDetail>(`/cities/${encodeURIComponent(state)}/${encodeURIComponent(city)}/listing-detail`);
export type DatasetField = { name: string; type: string; unit?: string };
export type DatasetMeta = { id: string; title: string; grain: string | null; geo_keys: string[]; fields: DatasetField[]; source: string | null; as_of: string | null; caveats: string | null; total: number };
export type CityListingDataset = DatasetMeta & { coverage: (AskingCoverage & { state: string; city: string })[] };
/** The catalog row + the exclusion receipt of the city-listings dataset (one row of data is enough: the page shows the receipt, not rows). */
export const getCityListingDataset = () => apiGet<CityListingDataset>(`/datasets/city_listing_summary?limit=1`);
export type GujaratCoverage = { source_platform: string; city: string; transaction_type: string; segment: string; rows_total: number; duplicates_removed: number; listings: number; rows_used: number; rows_out_of_bounds: number; rows_invalid: number };
export type GujaratRow = { source_platform: string; city: string; transaction_type: string; segment: string; property_type: string; as_of: string; n: number; price_p10: number | string; price_median: number | string; price_p90: number | string };
export type GujaratDataset = DatasetMeta & { rows: GujaratRow[]; coverage: GujaratCoverage[] };
/** Every row of a paged dataset, in the API's fixed order: pages until returned == total, with a bound. `complete` is false only if the bound stopped it. */
export async function pageAll<T>(fetchPage: (offset: number) => Promise<{ rows: T[]; total: number } | null>, maxPages = 20): Promise<{ rows: T[]; total: number; complete: boolean } | null> {
  const first = await fetchPage(0);
  if (!first) return null;
  const rows = [...first.rows];
  for (let page = 1; rows.length < first.total && page < maxPages; page++) {
    const next = await fetchPage(rows.length);
    if (!next || next.rows.length === 0) break;
    rows.push(...next.rows);
  }
  return { rows, total: first.total, complete: rows.length >= first.total };
}
const GUJ_PAGE = 1000;
export type GujaratFull = GujaratDataset & { complete: boolean };
export async function getGujaratDataset(): Promise<GujaratFull | null> {
  let head: GujaratDataset | null = null;
  const all = await pageAll<GujaratRow>(async (offset) => {
    const d = await apiGet<GujaratDataset>(`/datasets/gujarat_listing_summary?limit=${GUJ_PAGE}&offset=${offset}`);
    if (d && offset === 0) head = d;
    return d ? { rows: d.rows, total: d.total } : null;
  });
  return all && head ? { ...(head as GujaratDataset), rows: all.rows, complete: all.complete } : null;
}
export type GujaratGlance = { used: number; listings: number; asOf: string | null; total: number };
/** A light read for the entry links: counts from the coverage receipt (state-wide, or one city), the catalog's newest capture date. */
export async function getGujaratGlance(city?: string): Promise<GujaratGlance | null> {
  const d = await apiGet<GujaratDataset>(`/datasets/gujarat_listing_summary?limit=1${city ? `&state=Gujarat&city=${encodeURIComponent(city)}` : ""}`);
  if (!d || d.total === 0) return null;
  const sum = (f: (c: GujaratCoverage) => number) => d.coverage.reduce((a, c) => a + f(c), 0);
  return { used: sum((c) => c.rows_used), listings: sum((c) => c.listings), asOf: d.as_of, total: d.total };
}
/** The published summary rows of ONE Gujarat city (scoped by the API; a few dozen rows). */
export const getGujaratCityRows = (city: string) => apiGet<GujaratDataset>(`/datasets/gujarat_listing_summary?state=Gujarat&city=${encodeURIComponent(city)}&limit=1000`);
export type PipelineRow = { state: string; district: string; status: string; projects: number; projects_with_units: number; completion_passed: number; units_residential: number | string; units_commercial: number | string; units_other: number | string; units_booked: number | string; units_unbooked: number | string; projects_with_booking: number; as_of_min: string; as_of: string; drop_id: string };
export type PipelineCoverage = { state: string; district: string; projects_total: number; projects_with_status: number; projects_with_units: number; projects_with_booking: number; drop_id: string };
export type PipelineDataset = DatasetMeta & { rows: PipelineRow[]; coverage: PipelineCoverage[] };
/** The GujRERA project pipeline for every district that has it (a handful of rows; one cached fetch feeds every city page). */
export type JantriRow = { state: string; district: string; taluka: string; village: string; land_type: string; survey_rows: number; j1_min: number | string; j1_median: number | string; j1_max: number | string; j2_median: number | string | null; as_of_min: string; as_of: string; drop_id: string };
export type JantriDataset = DatasetMeta & { rows: JantriRow[]; coverage: { state: string; district: string; rows_total: number; rows_with_rate: number; villages_total: number; villages_with_rate: number; drop_id: string }[] };
/** Jantri statutory land rates (village x land type), one district; null / absent until the dataset is published. */
export const getJantri = (district: string) => apiGet<JantriDataset>(`/datasets/jantri_village_rate?district=${encodeURIComponent(district)}&limit=5000`);
export const getGujraPipeline = () => apiGet<PipelineDataset>(`/datasets/gujrera_pipeline_summary?limit=1000`);
export type ContextFact = { dataset: string; scope: "city" | "state"; indicator: string; period: string; label: string; value: number; value2: number | null; unit: string; source: string };
export type CityContext = { city: ContextFact[]; state: ContextFact[]; note?: string };
export const getCityContext = (state: string, city: string) => apiGet<CityContext>(`/cities/${encodeURIComponent(state)}/${encodeURIComponent(city)}/context`);
export type MarketRate = { locality: string; kind: string; segment: string; period: string; name: string; low: number | null; avg: number | null; high: number | null; change_pct: number | null; n: number | null; feeds: number; unit: string };
export type CityMarketRates = { rows: MarketRate[]; source: string; note?: string };
/** Anonymous asking-rate benchmarks for a city (public listing feeds, aggregated, never named); null until published. */
export const getCityMarketRates = (state: string, city: string) => apiGet<CityMarketRates>(`/cities/${encodeURIComponent(state)}/${encodeURIComponent(city)}/market-rates`);
export type MacroPoint = { dataset: string; series: string; grp: string; period: string; state: string; value: number; value2: number | null; unit: string; note: string; source: string };
export type Macro = { rows: MacroPoint[]; note?: string };
/** National and state housing-finance and economy points; `dataset` is a comma list (omitted = all but the large state-finance series). null until published. */
export const getMacro = (dataset?: string) => apiGet<Macro>(`/macro${dataset ? `?dataset=${encodeURIComponent(dataset)}` : ""}`);
export type CivicWard = { ward_no: number; ward_name: string; ac_no: number; ac_name: string; total_population: number; sc_population: number | null };
export type CivicStation = { line: string; station_name: string; opened: string; opened_year: number | null; station_layout: string };
export type DelhiCivic = { wards: CivicWard[]; stations: CivicStation[]; colonies: number; source: string; note?: string };
export type CivicColony = { locality: string; ward_no: number; ward_name: string; ac_no: number; ac_name: string; census_ward_no: string; total_population: number | null; sc_population: number | null; match: "exact" | "folded" };
export type DelhiColonies = { colonies: CivicColony[]; matched: number; source: string; note?: string };
/** Delhi civic reference (2022 delimitation wards, public metro station list); null until published and for any other city. */
export const getDelhiCivic = (state: string, city: string) => apiGet<DelhiCivic>(`/cities/${encodeURIComponent(state)}/${encodeURIComponent(city)}/civic`);
/** MCD colonies whose name matches an area name (exact or folded only); null when none match. */
export const getDelhiColonies = (state: string, city: string, name: string) =>
  apiGet<DelhiColonies>(`/cities/${encodeURIComponent(state)}/${encodeURIComponent(city)}/civic-colonies?name=${encodeURIComponent(name)}`);
