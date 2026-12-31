// Shared page loaders. A 404 from the API is a 404 page; an unreachable API is a thrown error (500 page).
import { notFound } from "next/navigation";
import { mergeTypedPrices } from "./price-types";
import { getCityLocalities, getDistricts, getLocality, getStateCities, getStateStats, type CityLocalities, type LocalityPage } from "./api";
import { slugify } from "./format";
import { ALL_STATES } from "./states";

export const titleCase = (s: string): string => s.replace(/(^|-)([a-z])/g, (_m, a, b) => (a ? " " : "") + b.toUpperCase());

/** States with district and locality data. Every other state page is a lean list of its cities' price indices (never Gujarat's districts). */
export const DEEP_STATES = ["gujarat"];

/** A city whose district is not its own name: the map and GujRERA counts use the district. GIFT City is a city under Gujarat in Gandhinagar district. */
const CITY_DISTRICT: Record<string, string> = { "gift-city": "Gandhinagar" };
export function cityDistrict(city: string): string {
  return CITY_DISTRICT[slugify(city)] ?? city;
}

/** The canonical state or union territory name for a URL slug, or null when the slug is not one of India's 36. */
export function knownState(slug: string): string | null {
  return ALL_STATES.find((n) => slugify(n) === slug) ?? null;
}

/** State data, or null when the API has no city index for it (the page then renders an honest coverage page for a real state). */
export async function loadStateOrNull(state: string) {
  const cities = await getStateCities(state);
  return cities ? { cities, districts: await getDistricts(state) } : null;
}

export async function loadState(state: string) {
  const cities = await getStateCities(state);
  if (!cities) notFound();
  return { cities, districts: await getDistricts(state) };
}

/** The city a page slug names, by the same evidence the sitemap uses (cityIsIndexable): reviewed areas, a price index, or
 *  usable listings. null = no evidence anywhere = a real 404. */
export function resolveCityName(
  slug: string,
  ev: { areasCity: string | null; indexCities: string[]; totals: { city: string; usable: number }[] },
): string | null {
  // the state's own lists decide membership: a city with reviewed areas under the wrong state stays a 404
  const inState = ev.indexCities.find((c) => slugify(c) === slug) ?? ev.totals.find((t) => t.usable > 0 && slugify(t.city) === slug)?.city ?? null;
  if (ev.areasCity && slugify(ev.areasCity) === slug) return inState ? ev.areasCity : null;
  return inState;
}

export async function loadCity(state: string, city: string): Promise<CityLocalities & { stateName: string }> {
  const [data, stateRes, stats] = await Promise.all([getCityLocalities(city), getStateCities(state), getStateStats(state)]);
  if (!stateRes) notFound();
  const name = resolveCityName(city, { areasCity: data?.city ?? null, indexCities: stateRes.cities.map((c) => c.city), totals: stats?.city_totals ?? [] });
  if (!name) notFound();
  // reviewed areas: the full locality list; otherwise an index-only or market-only city page (no areas yet, never a 404)
  if (data?.city && name === data.city) return { ...data, stateName: stateRes.state };
  return { city: name, type: "flat", localities: [], city_gate: null, stateName: stateRes.state };
}

export async function loadLocality(state: string, city: string, locality: string): Promise<LocalityPage> {
  const data = await getLocality(locality, city);
  if (!data || slugify(data.state) !== state || slugify(data.city) !== city) notFound();
  return data;
}

/** A city's locality cards with each locality's lead typed price (flat, else house, else plot): the three type lists are read in parallel. */
export async function withTypedPrices<T extends { slug: string; price: import("./api").PriceNumber }>(city: string, flat: T[]): Promise<T[]> {
  const [house, plot] = await Promise.all([getCityLocalities(city, "house"), getCityLocalities(city, "plot")]);
  return mergeTypedPrices(flat, house?.localities ?? [], plot?.localities ?? []);
}
