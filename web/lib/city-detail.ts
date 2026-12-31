/* Template 2 detail blocks (2026-12-01): price per sq ft, size, localities and the seller / resale / furnishing mix of a city's source listings.
   Pure functions over the published detail aggregates (city_size_summary, city_locality_summary, city_facet); every function returns an empty list or null
   when its data is missing, so the page hides the block. A figure belongs to ONE source and ONE capture day; sources are never blended. */
import type { DetailFacet, DetailLocality, DetailSize } from "@/lib/api";

const MIN = 20, MIN_LOCALITY = 15, MIN_FACET = 10;
export const BHK = ["1", "2", "3", "4", "5+"] as const;
export type Bar = { label: string; median: number; lo: number; hi: number; n: number };
export type Share = { label: string; n: number; share: number };
export type Furn = { label: string; n: number; median: number; premium: number | null };
export type Dot = { label: string; x: number; y: number; n: number };

/** The source with the most sized listings (the one the single-portal detail blocks read). */
export function detailPortal(size: DetailSize[]): string | null {
  const tot = new Map<string, number>();
  for (const r of size) if (r.bedrooms === "all" && r.sub_type === "all" && r.property_type === "Residential") tot.set(r.source_platform, (tot.get(r.source_platform) ?? 0) + r.n);
  if (tot.size === 0) for (const r of size) tot.set(r.source_platform, (tot.get(r.source_platform) ?? 0) + r.n);
  return [...tot].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] ?? null;
}

const sale = (size: DetailSize[], source: string) => size.filter((r) => r.source_platform === source && r.transaction_type === "Sale" && r.property_type === "Residential" && r.n >= MIN);

/** Median price per sq ft by property type (sale, all sizes), dearest first. */
export function psfByType(size: DetailSize[], source: string): Bar[] {
  return sale(size, source).filter((r) => r.bedrooms === "all" && r.sub_type !== "all")
    .map((r) => ({ label: r.sub_type, median: r.psf_median, lo: r.psf_p10, hi: r.psf_p90, n: r.n })).sort((a, b) => b.median - a.median);
}
/** Median price per sq ft by bedroom count, apartments. */
export function psfByBhk(size: DetailSize[], source: string): Bar[] {
  return BHK.flatMap((b) => { const r = sale(size, source).find((x) => x.sub_type === "Apartment" && x.bedrooms === b); return r ? [{ label: `${b} BHK`, median: r.psf_median, lo: r.psf_p10, hi: r.psf_p90, n: r.n }] : []; });
}
/** Typical built-up area by bedroom count, apartments for sale (listing area, as the source states it). */
export function sizeByBhk(size: DetailSize[], source: string): Bar[] {
  return BHK.flatMap((b) => { const r = sale(size, source).find((x) => x.sub_type === "Apartment" && x.bedrooms === b); return r ? [{ label: `${b} BHK`, median: r.area_median, lo: r.area_p10, hi: r.area_p90, n: r.n }] : []; });
}

/** The localities of one source's sale listings: by listings count, or (15+ listings only) by price per sq ft, dearest first. */
export function topLocalities(loc: DetailLocality[], source: string, by: "n" | "psf", k: number): DetailLocality[] {
  const mine = loc.filter((l) => l.source_platform === source && l.transaction_type === "Sale");
  return (by === "n" ? [...mine].sort((a, b) => b.n - a.n || a.locality.localeCompare(b.locality)) : mine.filter((l) => l.n >= MIN_LOCALITY).sort((a, b) => b.psf_median - a.psf_median)).slice(0, k);
}
/** Dearest and cheapest locality (15+ listings each) by median price per sq ft; null with fewer than two. */
export function localitySpread(loc: DetailLocality[], source: string): { hi: DetailLocality; lo: DetailLocality } | null {
  const o = topLocalities(loc, source, "psf", 10_000);
  return o.length >= 2 ? { hi: o[0], lo: o[o.length - 1] } : null;
}
/** Localities with 15+ listings as points: listings count against median price per sq ft. */
export function localityPriceVsSupply(loc: DetailLocality[], source: string): Dot[] {
  return loc.filter((l) => l.source_platform === source && l.transaction_type === "Sale" && l.n >= MIN_LOCALITY).map((l) => ({ label: l.locality, x: l.n, y: l.psf_median, n: l.n }));
}

/** Share of each value of one facet (seller, nature, possession), whole-city scope; needs 10+ listings in all. */
export function mixShares(f: DetailFacet[], source: string, tx: "Sale" | "Rent", facet: string): Share[] {
  const mine = f.filter((x) => x.source_platform === source && x.transaction_type === tx && x.scope === "all" && x.facet === facet);
  const total = mine.reduce((a, x) => a + x.n, 0);
  if (total < MIN_FACET) return [];
  return mine.map((x) => ({ label: x.value, n: x.n, share: x.n / total })).sort((a, b) => b.n - a.n);
}
/** 2 BHK apartment median rent by furnishing (10+ listings each), with the premium over unfurnished where that row exists. */
export function furnishingRent(f: DetailFacet[], source: string): Furn[] {
  const order = ["Unfurnished", "Semi-Furnished", "Furnished"];
  const rows = f.filter((x) => x.source_platform === source && x.transaction_type === "Rent" && x.scope === "2bhk_apartment" && x.facet === "furnishing" && x.n >= MIN_FACET)
    .sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value));
  const base = rows.find((r) => r.value === "Unfurnished")?.price_median;
  return rows.map((r) => ({ label: r.value, n: r.n, median: r.price_median, premium: base && r.value !== "Unfurnished" ? r.price_median / base - 1 : null }));
}

/** A locality as shown: roman-numeral suffixes in capitals ("Greater Kailash Ii" -> "Greater Kailash II"). */
export const tidyLocality = (name: string): string => name.replace(/\s+(i{1,3}|iv)$/i, (m) => m.toUpperCase());
