/* The public description of the city-listings dataset: facts come ONLY from the published catalog row and its coverage receipt.
   No licence, no creator claim beyond "Growth Atlas", nothing that is not in the data. Pure functions, unit-tested. */
import { portalLabel } from "@/lib/portal-label";
import type { AskingCoverage, DatasetMeta } from "@/lib/api";

export const DATASET_PATH = "/datasets/city-listings";
export const API_PATH = "/api/v1/datasets/city_listing_summary";

export type CoverageRow = { source: string; city: string; state: string; date: string; delivered: number; used: number; outOfBounds: number; invalid: number; tx: string };
export type DatasetView = { rows: CoverageRow[]; cities: string[]; sources: string[]; dates: string[]; delivered: number; used: number; outOfBounds: number; invalid: number };

type Cov = AskingCoverage & { state?: string; city?: string };

export function datasetView(coverage: Cov[]): DatasetView {
  const rows = coverage
    .filter((c) => c.as_of && c.city)
    .map((c) => ({ source: portalLabel(c.source_platform), city: c.city as string, state: c.state ?? "", date: c.as_of as string, tx: c.transaction_type, delivered: c.rows_total, used: c.rows_used, outOfBounds: c.rows_out_of_bounds, invalid: c.rows_invalid }))
    .sort((a, b) => a.city.localeCompare(b.city) || a.source.localeCompare(b.source) || a.tx.localeCompare(b.tx) || a.date.localeCompare(b.date));
  const sum = (f: (r: CoverageRow) => number) => rows.reduce((a, r) => a + f(r), 0);
  const uniq = (f: (r: CoverageRow) => string) => [...new Set(rows.map(f))].sort();
  return { rows, cities: uniq((r) => r.city), sources: uniq((r) => r.source), dates: uniq((r) => r.date), delivered: sum((r) => r.delivered), used: sum((r) => r.used), outOfBounds: sum((r) => r.outOfBounds), invalid: sum((r) => r.invalid) };
}

export const pctOf = (a: number, b: number): string => (b ? `${((a / b) * 100).toFixed(1)}%` : "n/a");

/** schema.org Dataset for facts we can substantiate: name, description, dates, places, variables, the JSON distribution. No licence. */
export function datasetJsonLd(meta: DatasetMeta, v: DatasetView, base: string): Record<string, unknown> {
  const first = v.dates[0], last = v.dates[v.dates.length - 1];
  return {
    "@context": "https://schema.org",
    "@type": "Dataset",
    name: "Asking-price summaries from source property listings, five Indian cities",
    description: `Percentile summaries (10th, median, 90th) of asking prices and rents from ${v.sources.join(" and ")} property listings in ${v.cities.join(", ")}, split by source, capture date, property type and bedrooms. ${v.used.toLocaleString("en-IN")} of ${v.delivered.toLocaleString("en-IN")} delivered listings passed the data checks; each summary row needs at least 5 listings. Asking prices, not sale prices.`,
    url: base + DATASET_PATH,
    identifier: meta.id,
    creator: { "@type": "Organization", name: "Growth Atlas", url: base },
    // temporalCoverage = the CAPTURE dates. dateModified is deliberately absent: the catalog's as_of is a capture date, not a publication or
    // update time, and the public catalog does not expose a verified one yet.
    ...(first ? { temporalCoverage: first === last ? first : `${first}/${last}` } : {}),
    spatialCoverage: v.cities.map((c) => ({ "@type": "Place", name: c })),
    variableMeasured: meta.fields.map((f) => ({ "@type": "PropertyValue", name: f.name, ...(f.unit ? { unitText: f.unit } : {}) })),
    distribution: [{ "@type": "DataDownload", encodingFormat: "application/json", contentUrl: base + API_PATH }],
    isAccessibleForFree: true,
    measurementTechnique: "Percentiles of asking prices from source listings captured on one day; rows with a price outside stated bounds, an unreadable value or a missing field are excluded and counted.",
  };
}

export const FIELD_HELP: Record<string, string> = {
  source_platform: "The source the listings came from. Sources are never blended.",
  state: "State of the listing's city.",
  city: "City of the listing.",
  transaction_type: "Sale (price to buy) or Rent (per month).",
  property_type: "Residential, Commercial or Plot as the source labels it.",
  sub_type: "Apartment, Independent House, Villa, Builder Floor, PG/Hostel and so on; \"all\" is a labelled mix of every type.",
  bedrooms: "1 to 4, 5+, or \"all\" (every size, and the only value for non-residential rows).",
  as_of: "The day the listings were captured. Captures from different days are separate rows.",
  n: "Listings in this row (at least 5). A listing count, not source coverage.",
  price_p10: "10th percentile of asking price (₹; ₹ per month for rent).",
  price_median: "Median asking price (₹; ₹ per month for rent).",
  price_p90: "90th percentile of asking price (₹; ₹ per month for rent).",
};

export const STALE_DAYS = 14;
const DAY = 86_400_000;
/** How old the newest capture is, in whole days (UTC dates, so a render near midnight never flips by a timezone). */
export function ageDays(newest: string, now: Date): number | null {
  const t = Date.parse(`${newest}T00:00:00Z`);
  return Number.isNaN(t) ? null : Math.max(0, Math.floor((Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()) - t) / DAY));
}
export function freshnessLine(dates: string[], now: Date): { text: string; stale: boolean } {
  const newest = dates[dates.length - 1];
  const age = newest ? ageDays(newest, now) : null;
  if (age === null) return { text: "Capture dates are listed in the table below.", stale: false };
  const when = age === 0 ? "today" : age === 1 ? "1 day ago" : `${age} days ago`;
  return age > STALE_DAYS
    ? { text: `Newest capture: ${newest} (${when}). Older snapshot: not refreshed for over ${STALE_DAYS} days, so the figures describe the capture dates in the table, not today. They are still shown; judge how much they matter for you.`, stale: true }
    : { text: `Newest capture: ${newest} (${when}). Refreshed when a new capture is delivered; every figure carries its own capture date.`, stale: false };
}
