import { ApiUnavailable, getCityLocalities, getCities, getCityListingDataset, getGujaratDataset, getGujraPipeline, getMacro, getCoverage, getAreaCities, getStateCities, getStateStats } from "./api";
import { slugify } from "./format";
import { GEO_SHIPPED } from "./geo-shipped";
import { developerSitemapEntries } from "./developer-profile";
import { cityIndexable, localityEntries, placeRobots, stateCityEvidence, type SitemapEntry, type SitemapLevel } from "./seo";

/** Cities with reviewed areas that may have no listing totals of their own (GIFT City zones). */
/** Cities with published area pages (the locality sitemap walks these; each area is listed exactly when its page indexes). */
const AREA_CITIES_FALLBACK: [string, string][] = [["gujarat", "ahmedabad"], ["gujarat", "gift-city"], ["gujarat", "surat"], ["gujarat", "vadodara"], ["gujarat", "rajkot"], ["gujarat", "gandhinagar"], ["gujarat", "bhavnagar"], ["gujarat", "valsad"], ["gujarat", "anand"]];

/** Cities with published areas: read from the data, so a delivery that brings a new city's areas adds its pages with no code change. The constant above is only the fallback when the API cannot answer. */
async function areaCities(): Promise<[string, string][]> {
  const d = await getAreaCities().catch(() => null);
  return d?.cities.length ? d.cities.map((c) => [c.state, c.slug] as [string, string]) : AREA_CITIES_FALLBACK;
}

/** The indexability rule the city page applies (generateMetadata) and the sitemap lists: same inputs, same answer. */
export async function cityIsIndexable(state: string, citySlug: string, areas: number): Promise<boolean> {
  const [stats, sc] = await Promise.all([getStateStats(state), getStateCities(state)]);
  const e = stateCityEvidence(stats?.city_totals ?? [], sc?.cities ?? []).find((x) => slugify(x.city) === citySlug);
  return cityIndexable({ areas, usable: e?.usable ?? 0, indices: e?.indices ?? 0 });
}

/** Every city page with evidence, derived from the published directory (listing totals + index cities + area cities). */
async function evidencedCities(): Promise<[string, string][]> {
  const measured = (await getCoverage())?.states.filter((x) => x.measured).map((x) => slugify(x.state)) ?? [];
  const out = new Map<string, [string, string]>((await areaCities()).map(([s, c]) => [`${s}/${c}`, [s, c]]));
  for (const s of Array.from(new Set(["gujarat", ...measured]))) {
    const [stats, sc] = await Promise.all([getStateStats(s), getStateCities(s)]);
    for (const e of stateCityEvidence(stats?.city_totals ?? [], sc?.cities ?? [])) out.set(`${s}/${slugify(e.city)}`, [s, slugify(e.city)]);
  }
  return [...out.values()];
}

/** Entries for one sitemap level. Every entry is indexable; lastmod comes only from the API's publish history. */
export async function entriesFor(level: SitemapLevel): Promise<SitemapEntry[]> {
  if (level === "developer") return developerSitemapEntries(); // builder profiles with 3+ registered projects (web/data), no lastmod: the data ships with the build
  if (level === "country") {
    const rbi = await getCities("rbi_hpi");
    const ds = [
      ...((await getCityListingDataset().catch(() => null))?.total ? [{ path: "/datasets/city-listings" }] : []),
      ...((await getGujaratDataset().catch(() => null))?.total ? [{ path: "/datasets/gujarat-listings" }] : []),
      ...((await getGujraPipeline().catch(() => null))?.total ? [{ path: "/datasets/gujrera-pipeline" }] : []),
      ...((await getMacro().catch(() => null))?.rows.length ? [{ path: "/housing-finance" }] : []),
    ]; // each only once its dataset is published
    return [...(placeRobots((rbi?.cities.length ?? 0) > 0).index && GEO_SHIPPED ? [{ path: "/" }, { path: "/india" }] : [{ path: "/" }]), ...ds]; // /india redirects to / while geometry is withheld
  }
  if (level === "state") {
    const out: SitemapEntry[] = [];
    // every measured state page is listed exactly when it is indexable (placeRobots), the same rule its page applies
    const measured = (await getCoverage())?.states.filter((x) => x.measured).map((x) => slugify(x.state)) ?? [];
    for (const s of Array.from(new Set(["gujarat", ...measured]))) {
      const d = await getStateCities(s);
      if (d && placeRobots(d.cities.length > 0).index) out.push({ path: `/${s}` });
    }
    return out;
  }
  const out: SitemapEntry[] = [];
  for (const [s, c] of level === "city" ? await evidencedCities() : await areaCities()) {
    const data = await getCityLocalities(c);
    const areas = data?.localities.length ?? 0;
    // No lastmod on city entries: a City board shows district-wide content (e.g. units of projects placed in no area)
    // that no page_state row tracks yet, so any date taken from its areas could be stale. Omitted, never invented.
    if (level === "city" && (await cityIsIndexable(s, c, areas))) out.push({ path: `/${s}/${c}` });
    if (level === "locality" && data?.city) {
      // a locality whose only range is a house or plot range is still indexable (its page leads with that range)
      const elsewhere = new Set<string>();
      for (const t of ["house", "plot"] as const) for (const l of (await getCityLocalities(c, t))?.localities ?? []) if (l.price.tier === "range") elsewhere.add(l.slug);
      out.push(...localityEntries(data.localities, data.city_gate, `/${s}`, slugify(data.city), elsewhere));
    }
  }
  return out;
}

export { ApiUnavailable };
