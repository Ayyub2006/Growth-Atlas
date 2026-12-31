/* Template 2: the blocks a city page can show when the only data is the city-level source listing summary (no areas, no register, no statutory
   rates). Everything is computed here from published city_listing_summary rows + coverage; nothing is invented. Every function returns null
   (or an empty list) when its data is missing so the page simply hides that block. Source and date separation is kept: a figure belongs to ONE
   source and ONE capture day, and two sources are shown side by side, never blended. */
import type { AskingCoverage, AskingRow } from "@/lib/api";
import { portalLabel } from "@/lib/portal-label";

export const BHK = ["1", "2", "3", "4", "5+"] as const;
const n = (v: number | string) => Number(v);

/** The newest capture of each source (a source's rows on other days are older evidence, not shown in these blocks). */
export function latestRows(rows: AskingRow[]): AskingRow[] {
  const newest = new Map<string, string>();
  for (const r of rows) if (!newest.has(r.source_platform) || r.as_of > (newest.get(r.source_platform) as string)) newest.set(r.source_platform, r.as_of);
  return rows.filter((r) => r.as_of === newest.get(r.source_platform));
}
export function latestCoverage(cov: AskingCoverage[]): AskingCoverage[] {
  const newest = new Map<string, string>();
  for (const c of cov) if (c.as_of && (!newest.has(c.source_platform) || c.as_of > (newest.get(c.source_platform) as string))) newest.set(c.source_platform, c.as_of);
  return cov.filter((c) => c.as_of === newest.get(c.source_platform));
}

const pick = (rows: AskingRow[], source: string, tx: "Sale" | "Rent", ptype: string, sub: string, bhk: string) =>
  rows.find((r) => r.source_platform === source && r.transaction_type === tx && r.property_type === ptype && r.sub_type === sub && r.bedrooms === bhk);

/** Sources with data, biggest first by usable listings (coverage), so "primary" is the source that carries most of the city. */
export function portalsBySize(rows: AskingRow[], cov: AskingCoverage[]): string[] {
  const used = new Map<string, number>();
  for (const c of latestCoverage(cov)) used.set(c.source_platform, (used.get(c.source_platform) ?? 0) + c.rows_used);
  const sources = [...new Set(rows.map((r) => r.source_platform))];
  return sources.sort((a, b) => (used.get(b) ?? 0) - (used.get(a) ?? 0) || a.localeCompare(b));
}

export type Tile = { key: string; value: string; label: string };
export type YieldRow = { bhk: string; source: string; yld: number; rent: number; price: number; nSale: number; nRent: number };
export type Count = { label: string; v: number };
export type Gap = { bhk: string; tx: "Sale" | "Rent"; pct: number; a: number; b: number; nA: number; nB: number };
export type Band = { label: string; low: number; high: number; median: number; n: number; tx: "Sale" | "Rent" };
export type Quality = { source: string; tx: string; total: number; used: number; oob: number; invalid: number };
export type CompareRow = { city: string; state: string; value: number; n: number; self: boolean; asOf: string };

/** Gross asking yield by home size: median asking rent x 12 over median asking price, same source, same day, apartments, both sides with >= 20 listings. */
export function yieldByBhk(rows: AskingRow[]): YieldRow[] {
  const out: YieldRow[] = [];
  for (const source of [...new Set(rows.map((r) => r.source_platform))]) for (const bhk of BHK) {
    const sale = pick(rows, source, "Sale", "Residential", "Apartment", bhk), rent = pick(rows, source, "Rent", "Residential", "Apartment", bhk);
    if (!sale || !rent || sale.n < 20 || rent.n < 20) continue;
    const price = n(sale.price_median), rm = n(rent.price_median);
    if (!(price > 0) || !(rm > 0)) continue;
    out.push({ bhk, source, yld: (rm * 12 / price) * 100, rent: rm, price, nSale: sale.n, nRent: rent.n });
  }
  return out;
}

/** Listings by property type for sale (residential, all sizes), from the slices that reach 5 listings. */
export function typeMix(rows: AskingRow[], source: string): Count[] {
  return rows.filter((r) => r.source_platform === source && r.transaction_type === "Sale" && r.property_type === "Residential" && r.bedrooms === "all" && r.sub_type !== "all")
    .map((r) => ({ label: r.sub_type, v: r.n })).sort((a, b) => b.v - a.v);
}

/** Listings by bedroom count for sale (residential, every type). */
export function bhkMix(rows: AskingRow[], source: string): Count[] {
  return BHK.flatMap((b) => { const r = pick(rows, source, "Sale", "Residential", "all", b); return r ? [{ label: `${b} BHK`, v: r.n }] : []; });
}

/** How far the second source's median sits from the first's, per home size, where both sources have >= 30 listings. Different sources list different stock. */
export function portalGap(rows: AskingRow[], a: string, b: string): Gap[] {
  const out: Gap[] = [];
  for (const tx of ["Sale", "Rent"] as const) for (const bhk of BHK) {
    const ra = pick(rows, a, tx, "Residential", "Apartment", bhk), rb = pick(rows, b, tx, "Residential", "Apartment", bhk);
    if (!ra || !rb || ra.n < 30 || rb.n < 30) continue;
    out.push({ bhk, tx, pct: (n(rb.price_median) / n(ra.price_median) - 1) * 100, a: n(ra.price_median), b: n(rb.price_median), nA: ra.n, nB: rb.n });
  }
  return out;
}

/** Commercial asking ranges by sub type for the primary source (>= 10 listings), sale and rent kept apart. */
export function commercialBands(rows: AskingRow[], source: string): Band[] {
  return rows.filter((r) => r.source_platform === source && r.property_type === "Commercial" && r.bedrooms === "all" && r.sub_type !== "all" && r.n >= 10)
    .map((r) => ({ label: r.sub_type, low: n(r.price_p10), high: n(r.price_p90), median: n(r.price_median), n: r.n, tx: r.transaction_type }));
}

/** What share of each delivery passed the checks (used) against out-of-bounds and invalid rows. */
export function quality(cov: AskingCoverage[]): Quality[] {
  return latestCoverage(cov).filter((c) => c.rows_total > 0).map((c) => ({ source: c.source_platform, tx: c.transaction_type, total: c.rows_total, used: c.rows_used, oob: c.rows_out_of_bounds, invalid: c.rows_invalid }));
}

/** One median per city for the same source, home size and transaction: the source that has it for the most cities, the page's own city marked. Needs >= 4 cities. */
export function compareCities(all: AskingRow[], city: string, tx: "Sale" | "Rent", bhk = "2"): { source: string; rows: CompareRow[] } | null {
  const bySource = new Map<string, Map<string, CompareRow>>();
  // each city's newest capture per source (cities are delivered on different days, so the newest day of ALL rows would drop the earlier cities)
  const newest = new Map<string, string>();
  for (const r of all) { const k = `${r.source_platform}|${r.state}|${r.city}`; if (!newest.has(k) || r.as_of > (newest.get(k) as string)) newest.set(k, r.as_of); }
  for (const r of all.filter((x) => x.as_of === newest.get(`${x.source_platform}|${x.state}|${x.city}`)).filter((x) => x.transaction_type === tx && x.property_type === "Residential" && x.sub_type === "Apartment" && x.bedrooms === bhk && x.n >= 30)) {
    const m = bySource.get(r.source_platform) ?? new Map<string, CompareRow>();
    m.set(`${r.state}|${r.city}`, { city: r.city, state: r.state, value: n(r.price_median), n: r.n, self: r.city === city, asOf: r.as_of });
    bySource.set(r.source_platform, m);
  }
  let best: { source: string; rows: CompareRow[] } | null = null;
  for (const [source, m] of bySource) if (!best || m.size > best.rows.length) best = { source, rows: [...m.values()] };
  if (!best || best.rows.length < 4 || !best.rows.some((x) => x.self)) return null;
  best.rows.sort((a, b) => b.value - a.value);
  return best;
}

/** Headline tiles: usable listings, then the primary source's 2 BHK apartment buy and rent medians and their gross yield. */
export function tiles(rows: AskingRow[], cov: AskingCoverage[], fmt: (v: number) => string): Tile[] {
  const out: Tile[] = [];
  const used = latestCoverage(cov).reduce((a, c) => a + c.rows_used, 0);
  const primary = portalsBySize(rows, cov)[0];
  if (used > 0) out.push({ key: "listings", value: used.toLocaleString("en-IN"), label: "usable listings, latest capture" });
  if (primary) {
    const sale = pick(rows, primary, "Sale", "Residential", "Apartment", "2"), rent = pick(rows, primary, "Rent", "Residential", "Apartment", "2");
    if (sale) out.push({ key: "buy", value: fmt(n(sale.price_median)), label: `median 2 BHK apartment asking, ${portalLabel(primary)}` });
    if (rent) out.push({ key: "rent", value: `${fmt(n(rent.price_median))}/mo`, label: `median 2 BHK apartment rent, ${portalLabel(primary)}` });
    if (sale && rent && n(sale.price_median) > 0) out.push({ key: "yield", value: `${((n(rent.price_median) * 12 / n(sale.price_median)) * 100).toFixed(1)}%`, label: "gross asking yield, 2 BHK apartment" });
  }
  return out;
}

/* ---- Delhi-style blocks (2026-12-01): type, ladder, spread, balance, other stock, peers on yield, index peak. All use p10 / median / p90 and counts only. ---- */
const MIN = 20;
export type Share = { source: string; items: Count[]; total: number };
export type TypeRow = { source: string; sub: string; sale: number; nSale: number; rent?: number; nRent?: number; yld?: number; years?: number };
export type Rung = { bhk: string; median: number; n: number; step: number | null };
export type Spread = { source: string; bhk: string; ratio: number; lo: number; hi: number; n: number };
export type Balance = { source: string; sale: number; rent: number; ratio: number };
export type Other = { label: string; tx: "Sale" | "Rent"; source: string; median: number; lo: number; hi: number; n: number };
export type TypeGap = { sub: string; pct: number; a: number; b: number; nA: number; nB: number };
export type Peak = { peak: number; period: string; latest: number; fromPeakPct: number };
const sources = (rows: AskingRow[]) => [...new Set(rows.map((r) => r.source_platform))].sort();

/** For-sale residential listings by property type per source (types with 5+ listings), biggest first. Shows what each source's stock is made of. */
export function supplyMixByPortal(rows: AskingRow[]): Share[] {
  return sources(rows).map((source) => {
    const items = typeMix(rows, source).filter((t) => t.v >= 5);
    return { source, items, total: items.reduce((a, t) => a + t.v, 0) };
  }).filter((s) => s.items.length >= 2);
}

/** 2 BHK (or the given size) by property type, per portal: median asking price, plus rent, gross yield and years of rent where the rent side has 50+ listings (villas never: their rent and sale stock differ). */
export function typeEconomics(rows: AskingRow[], bhk = "2"): TypeRow[] {
  const out: TypeRow[] = [];
  for (const source of sources(rows)) for (const sub of ["Apartment", "Builder Floor", "Independent House", "Villa"]) {
    const sale = pick(rows, source, "Sale", "Residential", sub, bhk), rent = pick(rows, source, "Rent", "Residential", sub, bhk);
    if (!sale || sale.n < MIN || !(n(sale.price_median) > 0)) continue;
    const row: TypeRow = { source, sub, sale: n(sale.price_median), nSale: sale.n };
    if (rent && rent.n >= 50 && sub !== "Villa" && n(rent.price_median) > 0) { // villas listed for rent are a different (luxury) stock from villas for sale: no yield
      row.rent = n(rent.price_median); row.nRent = rent.n;
      row.yld = (row.rent * 12 / row.sale) * 100; row.years = row.sale / (row.rent * 12);
    }
    out.push(row);
  }
  return out;
}

/** Apartment sale medians by bedroom count for one source (20+ listings), with the multiple over the previous size present. */
export function bedroomLadder(rows: AskingRow[], source: string): Rung[] {
  const out: Rung[] = [];
  let prev: number | null = null;
  for (const bhk of BHK) {
    const r = pick(rows, source, "Sale", "Residential", "Apartment", bhk);
    if (!r || r.n < MIN || !(n(r.price_median) > 0)) continue;
    const median = n(r.price_median);
    out.push({ bhk, median, n: r.n, step: prev ? median / prev : null });
    prev = median;
  }
  return out;
}

/** 90th over 10th percentile of apartment asking prices per size and source (20+ listings): how long the expensive tail is. */
export function spreadBySize(rows: AskingRow[]): Spread[] {
  const out: Spread[] = [];
  for (const source of sources(rows)) for (const bhk of BHK) {
    const r = pick(rows, source, "Sale", "Residential", "Apartment", bhk);
    if (!r || r.n < MIN || !(n(r.price_p10) > 0)) continue;
    out.push({ source, bhk, ratio: n(r.price_p90) / n(r.price_p10), lo: n(r.price_p10), hi: n(r.price_p90), n: r.n });
  }
  return out;
}

/** Rent listings per for-sale listing, residential, per source. Listing records, not unique homes. */
export function listingBalance(rows: AskingRow[]): Balance[] {
  const out: Balance[] = [];
  for (const source of sources(rows)) {
    const sale = pick(rows, source, "Sale", "Residential", "all", "all"), rent = pick(rows, source, "Rent", "Residential", "all", "all");
    if (sale && rent && sale.n >= 50 && rent.n >= 50) out.push({ source, sale: sale.n, rent: rent.n, ratio: rent.n / sale.n });
  }
  return out;
}

const OTHER: [string, string, string, "Sale" | "Rent"][] = [["PG / Hostel", "Residential", "PG / hostel", "Rent"], ["Plot / Land", "Plot", "Plot / land", "Sale"], ["Penthouse", "Residential", "Penthouse", "Sale"]];
/** PG / hostel rent, plot asking and penthouse asking per source, 10+ listings each. */
export function otherStock(rows: AskingRow[]): Other[] {
  const out: Other[] = [];
  for (const source of sources(rows)) for (const [sub, ptype, label, tx] of OTHER) {
    const r = pick(rows, source, tx, ptype, sub, "all");
    if (r && r.n >= 10 && n(r.price_median) > 0) out.push({ label, tx, source, median: n(r.price_median), lo: n(r.price_p10), hi: n(r.price_p90), n: r.n });
  }
  return out;
}

/** How far the second source's 2 BHK for-sale median sits from the first's, by property type, where both have 30+ listings. */
export function portalGapByType(rows: AskingRow[], a: string, b: string): TypeGap[] {
  const out: TypeGap[] = [];
  for (const sub of ["Apartment", "Builder Floor", "Independent House", "Villa"]) {
    const ra = pick(rows, a, "Sale", "Residential", sub, "2"), rb = pick(rows, b, "Sale", "Residential", sub, "2");
    if (!ra || !rb || ra.n < 30 || rb.n < 30) continue;
    out.push({ sub, pct: (n(rb.price_median) / n(ra.price_median) - 1) * 100, a: n(ra.price_median), b: n(rb.price_median), nA: ra.n, nB: rb.n });
  }
  return out;
}

/** Gross asking yield of a 2 BHK apartment per city on one source (newest capture of each city, 30+ listings both sides). Needs 4 cities including this one. */
export function compareYield(all: AskingRow[], city: string): { source: string; rows: CompareRow[] } | null {
  const newest = new Map<string, string>();
  for (const r of all) { const k = `${r.source_platform}|${r.state}|${r.city}`; if (!newest.has(k) || r.as_of > (newest.get(k) as string)) newest.set(k, r.as_of); }
  const cur = all.filter((r) => r.as_of === newest.get(`${r.source_platform}|${r.state}|${r.city}`) && r.property_type === "Residential" && r.sub_type === "Apartment" && r.bedrooms === "2" && r.n >= 30);
  let best: { source: string; rows: CompareRow[] } | null = null;
  for (const source of sources(cur)) {
    const rowsOut: CompareRow[] = [];
    for (const c of new Map(cur.filter((r) => r.source_platform === source).map((r) => [`${r.state}|${r.city}`, r])).values()) {
      const sale = cur.find((r) => r.source_platform === source && r.state === c.state && r.city === c.city && r.transaction_type === "Sale");
      const rent = cur.find((r) => r.source_platform === source && r.state === c.state && r.city === c.city && r.transaction_type === "Rent");
      if (sale && rent && n(sale.price_median) > 0) rowsOut.push({ city: c.city, state: c.state, value: (n(rent.price_median) * 12 / n(sale.price_median)) * 100, n: Math.min(sale.n, rent.n), self: c.city === city, asOf: sale.as_of });
    }
    if (!best || rowsOut.length > best.rows.length) best = { source, rows: rowsOut };
  }
  if (!best || best.rows.length < 4 || !best.rows.some((x) => x.self)) return null;
  best.rows.sort((a, b) => b.value - a.value);
  return best;
}

/** The highest value of an index series, when it was, and how far the latest value sits from it. */
export function indexPeak(points: { period: string; value: number }[]): Peak | null {
  if (points.length < 3) return null;
  const top = points.reduce((a, p) => (p.value > a.value ? p : a)), last = points[points.length - 1];
  return { peak: top.value, period: top.period, latest: last.value, fromPeakPct: (last.value / top.value - 1) * 100 };
}
