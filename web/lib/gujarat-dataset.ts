/* Public description of the Gujarat listings dataset (deduplicated source listings, per source and capture date). Facts only from the
   published catalog row, its rows and its coverage receipt. Pure functions, unit-tested. */
import { portalLabel } from "@/lib/portal-label";
import type { DatasetMeta, GujaratCoverage, GujaratRow } from "@/lib/api";

export const GUJ_PATH = "/datasets/gujarat-listings";
export const GUJ_API = "/api/v1/datasets/gujarat_listing_summary";

export type CovGroup = { source: string; segment: string; tx: string; rows: number; repeats: number; listings: number; used: number; oob: number; invalid: number };
export type CityLine = { city: string; n: number; p10: number; median: number; p90: number; asOf: string };
export type GujView = { groups: CovGroup[]; rows: number; repeats: number; listings: number; used: number; oob: number; invalid: number; cities: string[]; sources: string[]; delivered: string[]; dates: string[] };  // sources = those with a published summary row (usable prices); delivered = every source in the coverage receipt

export function gujView(cov: GujaratCoverage[], rows: GujaratRow[]): GujView {
  const m = new Map<string, CovGroup>();
  for (const c of cov) {
    const k = `${c.source_platform}|${c.segment}|${c.transaction_type}`;
    const g = m.get(k) ?? { source: portalLabel(c.source_platform), segment: c.segment, tx: c.transaction_type, rows: 0, repeats: 0, listings: 0, used: 0, oob: 0, invalid: 0 };
    g.rows += c.rows_total; g.repeats += c.duplicates_removed; g.listings += c.listings; g.used += c.rows_used; g.oob += c.rows_out_of_bounds; g.invalid += c.rows_invalid;
    m.set(k, g);
  }
  const groups = [...m.values()].sort((a, b) => b.rows - a.rows);
  const sum = (f: (g: CovGroup) => number) => groups.reduce((a, g) => a + f(g), 0);
  const uniq = (xs: string[]) => [...new Set(xs)].sort();
  return { groups, rows: sum((g) => g.rows), repeats: sum((g) => g.repeats), listings: sum((g) => g.listings), used: sum((g) => g.used), oob: sum((g) => g.oob), invalid: sum((g) => g.invalid), cities: uniq(rows.map((r) => r.city)), sources: uniq(rows.map((r) => portalLabel(r.source_platform))), delivered: uniq(cov.map((c) => portalLabel(c.source_platform))), dates: uniq(rows.map((r) => r.as_of)) };
}

/** Per city: flats for one source, transaction and (newest) capture date, biggest cities first. Empty when a city has fewer than 5 listings. */
export function cityLines(rows: GujaratRow[], source: string, tx: "Sale" | "Rent", limit = 12): { asOf: string | null; lines: CityLine[] } {
  const mine = rows.filter((r) => r.source_platform === source && r.transaction_type === tx && r.segment === "residential" && r.property_type === "flat");
  const asOf = mine.map((r) => r.as_of).sort().pop() ?? null;
  const lines = mine.filter((r) => r.as_of === asOf).map((r) => ({ city: r.city, n: r.n, p10: Number(r.price_p10), median: Number(r.price_median), p90: Number(r.price_p90), asOf: r.as_of })).sort((a, b) => b.n - a.n).slice(0, limit);
  return { asOf, lines };
}

export const gujJsonLd = (meta: DatasetMeta, v: GujView, base: string): Record<string, unknown> => ({
  "@context": "https://schema.org",
  "@type": "Dataset",
  name: "Asking-price summaries from source property listings, Gujarat cities",
  description: `Percentile summaries (10th, median, 90th) of asking prices and rents from ${v.delivered.join(", ")} property listings in ${v.cities.length} Gujarat cities (${v.delivered.filter((x) => !v.sources.includes(x)).length ? `${v.delivered.filter((x) => !v.sources.includes(x)).join(", ")} sent no usable price, ` : ""}summaries only for ${v.sources.join(", ")}), one row per source, city, transaction, segment, property type and capture date. ${v.used.toLocaleString("en-IN")} of ${v.listings.toLocaleString("en-IN")} source-deduplicated listings passed the data checks (${v.rows.toLocaleString("en-IN")} rows delivered; repeats of an advert are counted once per source). Counts are listing records, not unique properties: the same home can appear on several sources. Asking prices, not sale prices.`,
  url: base + GUJ_PATH,
  identifier: meta.id,
  creator: { "@type": "Organization", name: "Growth Atlas", url: base },
  ...(v.dates.length ? { temporalCoverage: v.dates.length === 1 ? v.dates[0] : `${v.dates[0]}/${v.dates[v.dates.length - 1]}` } : {}),
  spatialCoverage: { "@type": "Place", name: "Gujarat, India" },
  variableMeasured: meta.fields.map((f) => ({ "@type": "PropertyValue", name: f.name, ...(f.unit ? { unitText: f.unit } : {}) })),
  distribution: [{ "@type": "DataDownload", encodingFormat: "application/json", contentUrl: base + GUJ_API }],
  isAccessibleForFree: true,
});

/** A city cell links to its Growth Atlas city page only when that page is known to exist (never a guessed URL). */
export const cityHref = (city: string, known: ReadonlySet<string>, slug: (s: string) => string): string | null => (known.has(slug(city)) ? `/gujarat/${slug(city)}` : null);

/** City slugs that have a page, by the SAME rule the city route uses (lib/site.ts resolveCityName): the state's index cities plus any city with usable listings. */
export function knownCitySlugs(indexCities: string[], totals: { city: string; usable: number }[], slug: (s: string) => string): Set<string> {
  return new Set([...indexCities, ...totals.filter((t) => t.usable > 0).map((t) => t.city)].map(slug));
}

/** "A", "A and B", "A, B and C" */
export const listNames = (xs: string[]): string => (xs.length <= 1 ? (xs[0] ?? "") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);

export const FEW_LISTINGS = 30; // a visible cue only: such a city is still plotted, listed and clickable
export type PortalCityItem = { name: string; value: number; n: number; tip: string; href?: string; valueText: string; basis: string; asOf: string; few: boolean };

/** One comparable slice (one source, Sale, residential flats, the newest single capture date) as map/list items. Every city stays in; small n only gets a cue. */
export function portalCityItems(rows: GujaratRow[], source: string, known: ReadonlySet<string>, slug: (s: string) => string, fmt: (n: number) => string): { asOf: string | null; items: PortalCityItem[] } {
  const { asOf, lines } = cityLines(rows, source, "Sale", 1000);
  const items = lines.map((l) => {
    const few = l.n < FEW_LISTINGS;
    const range = `${fmt(l.p10)} – ${fmt(l.p90)}`;
    return {
      name: l.city, value: l.median, n: l.n, few, basis: portalLabel(source), asOf: l.asOf, href: cityHref(l.city, known, slug) ?? undefined,
      valueText: `median ${fmt(l.median)} (10th–90th ${range})${few ? " · few listings" : ""}`,
      tip: `${l.city}: ${portalLabel(source)} flats for sale, median asking ${fmt(l.median)} (10th–90th percentile ${range}), ${l.n} listings${few ? " (few: read with care)" : ""}, captured ${l.asOf}. Source asking prices.`,
    };
  });
  return { asOf, items };
}

/** The visible cue when a paged fetch stopped early: the map and list then show part of the city set, and say so. Null when complete. */
export const partialPreviewText = (complete: boolean, returned: number, total: number): string | null =>
  complete ? null : `Partial preview: this map and list use ${returned.toLocaleString("en-IN")} of ${total.toLocaleString("en-IN")} summary rows, so some cities may be missing here.`;

export type SourceRow = { source: string; n: number; p10: number; median: number; p90: number; few: boolean };

/** One city, one comparable slice: Sale, residential flats, the newest capture date on which at least TWO sources have a published row.
    One row per source, biggest sample first (never sorted by price, never averaged: the sources are not matched to each other). Null when no date has two sources. */
export function sourceCompare(rows: GujaratRow[]): { asOf: string; rows: SourceRow[]; span: { lo: number; hi: number; sources: number } } | null {
  const flats = rows.filter((r) => r.transaction_type === "Sale" && r.segment === "residential" && r.property_type === "flat");
  const dates = [...new Set(flats.map((r) => r.as_of))].sort().reverse();
  for (const d of dates) {
    const day = flats.filter((r) => r.as_of === d);
    if (new Set(day.map((r) => r.source_platform)).size < 2) continue;
    const shown = day
      .map((r) => ({ source: portalLabel(r.source_platform), n: r.n, p10: Number(r.price_p10), median: Number(r.price_median), p90: Number(r.price_p90), few: r.n < FEW_LISTINGS }))
      .sort((a, b) => b.n - a.n || a.source.localeCompare(b.source));
    const meds = shown.map((r) => r.median); // the span of the SHOWN source medians: no cutoff, no weighting, no average
    return { asOf: d, rows: shown, span: { lo: Math.min(...meds), hi: Math.max(...meds), sources: shown.length } };
  }
  return null;
}
