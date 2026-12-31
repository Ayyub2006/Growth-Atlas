/* State market overview (non-Gujarat state pages): pure reductions of the published city listing summaries into what a state page draws.
   One source per comparison (never blended across sources), each city at its own newest capture, asking prices only (never prices paid).
   Every function returns an empty list / null when its data is missing so the page omits that block instead of drawing zeros. */
import type { AskingRow, IndexNumber } from "@/lib/api";
import { rupeeShort, slugify } from "@/lib/format";

export const MIN_BAND = 20; // listings a city needs for a price band or a yield side (same floor as lib/city-level.ts)
const n = (v: number | string) => Number(v);

export type CityBand = { city: string; lo: number; mid: number; hi: number; n: number; asOf: string };
export type CityDepth = { city: string; n: number };
export type CityYield = { city: string; yld: number; rent: number; price: number; nSale: number; nRent: number };
export type DirSeries = { city: string; pts: { x: string; v: number }[] };
export type Direction = { measure: "rbi_hpi" | "nhb_residex"; xs: string[]; series: DirSeries[] };

/** This state's rows, each city at its newest capture per source (cities are delivered on different days). */
export function stateRows(all: AskingRow[], stateName: string): AskingRow[] {
  const mine = all.filter((r) => slugify(r.state) === slugify(stateName));
  const newest = new Map<string, string>();
  for (const r of mine) { const k = `${r.source_platform}|${r.city}`; if (!newest.has(k) || r.as_of > (newest.get(k) as string)) newest.set(k, r.as_of); }
  return mine.filter((r) => r.as_of === newest.get(`${r.source_platform}|${r.city}`));
}

const pick = (rows: AskingRow[], source: string, city: string, tx: "Sale" | "Rent", sub: string, bhk: string) =>
  rows.find((r) => r.source_platform === source && r.city === city && r.transaction_type === tx && r.property_type === "Residential" && r.sub_type === sub && r.bedrooms === bhk);

const usable = (r: AskingRow | undefined): r is AskingRow => !!r && r.n >= MIN_BAND && n(r.price_median) > 0;

/** The one source used for every price comparison: the one with the most cities that have a usable all-sizes apartment sale slice (ties: more records, then name). */
export function chooseSource(rows: AskingRow[]): string | null {
  const stat = new Map<string, { cities: Set<string>; recs: number }>();
  for (const r of rows) {
    if (r.transaction_type !== "Sale" || r.property_type !== "Residential" || r.sub_type !== "Apartment" || r.bedrooms !== "all" || !usable(r)) continue;
    const s = stat.get(r.source_platform) ?? { cities: new Set<string>(), recs: 0 };
    s.cities.add(r.city); s.recs += r.n; stat.set(r.source_platform, s);
  }
  return [...stat.entries()].sort((a, b) => b[1].cities.size - a[1].cities.size || b[1].recs - a[1].recs || a[0].localeCompare(b[0]))[0]?.[0] ?? null;
}

/** Flat (apartment) for-sale asking per city: 10th percentile, median, 90th percentile; 20+ listings; sorted by median, dearest first. */
export function cityBands(rows: AskingRow[], source: string): CityBand[] {
  const out: CityBand[] = [];
  for (const city of new Set(rows.map((r) => r.city))) {
    const r = pick(rows, source, city, "Sale", "Apartment", "all");
    if (!usable(r)) continue;
    const lo = n(r.price_p10), hi = n(r.price_p90), mid = n(r.price_median);
    if (!(lo > 0) || !(lo <= mid && mid <= hi)) continue; // a band that does not bracket its own median is a data fault: never drawn
    out.push({ city, lo, mid, hi, n: r.n, asOf: r.as_of });
  }
  return out.sort((a, b) => b.mid - a.mid || a.city.localeCompare(b.city));
}

/** Usable residential listing records per city (sale + rent, every source, all types and sizes). Records, not unique homes. */
export function cityDepth(rows: AskingRow[]): CityDepth[] {
  const by = new Map<string, number>();
  for (const r of rows) if (r.property_type === "Residential" && r.sub_type === "all" && r.bedrooms === "all" && r.n > 0) by.set(r.city, (by.get(r.city) ?? 0) + r.n);
  return [...by.entries()].map(([city, v]) => ({ city, n: v })).sort((a, b) => b.n - a.n || a.city.localeCompare(b.city));
}
export const totalRecords = (d: CityDepth[]): number => d.reduce((a, x) => a + x.n, 0);

/** Gross asking yield of a 2 BHK apartment per city: median rent x 12 over median asking price, same source and day, 20+ listings on both sides. */
export function cityYields(rows: AskingRow[], source: string): CityYield[] {
  const out: CityYield[] = [];
  for (const city of new Set(rows.map((r) => r.city))) {
    const sale = pick(rows, source, city, "Sale", "Apartment", "2"), rent = pick(rows, source, city, "Rent", "Apartment", "2");
    if (!usable(sale) || !usable(rent) || sale.as_of !== rent.as_of) continue;
    const price = n(sale.price_median), rm = n(rent.price_median);
    out.push({ city, yld: (rm * 12 / price) * 100, rent: rm, price, nSale: sale.n, nRent: rent.n });
  }
  return out.sort((a, b) => b.yld - a.yld || a.city.localeCompare(b.city));
}

export function median(xs: number[]): number | null {
  const s = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!s.length) return null;
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** Latest year-over-year change of one index measure per city (from the state's city list), and the median across the cities that state one. */
export function indexChange(cities: { city: string; indices: IndexNumber[] }[], measure: "rbi_hpi" | "nhb_residex"): { median: number; cities: number; period: string; provisional: boolean } | null {
  const have = cities.flatMap((c) => { const i = c.indices.find((x) => x.measure === measure); return i && i.yoy_pct != null ? [i] : []; });
  const m = median(have.map((i) => i.yoy_pct as number));
  if (m == null) return null;
  const last = [...have].sort((a, b) => pKey(a.period) - pKey(b.period)).pop() as IndexNumber;
  return { median: m, cities: have.length, period: last.period, provisional: last.provisional };
}

/** Chronological key: RBI "Q1.2026-27" (fiscal quarter), NHB "Mar-2025", ISO dates. Unknown labels sort first. */
export function pKey(p: string): number {
  const q = /^Q([1-4])\.(\d{4})-\d{2}$/.exec(p);
  if (q) return Number(q[2]) * 100 + Number(q[1]) * 3;
  const my = /^([A-Za-z]{3})[a-z]*[-\s](\d{4})$/.exec(p);
  if (my) { const m = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].indexOf(my[1].toLowerCase()); return m < 0 ? 0 : Number(my[2]) * 100 + m + 1; }
  const iso = /^(\d{4})-(\d{2})/.exec(p);
  return iso ? Number(iso[1]) * 100 + Number(iso[2]) : 0;
}

/** Year-over-year change lines (comparable across cities whatever each index's base) for cities with 3+ points, on one shared period axis.
    RBI is preferred; NHB is used only when RBI has fewer than 2 qualifying cities. The two are never drawn together. Cities come in the caller's order, capped. */
export function direction(byCity: { city: string; rbi: IndexNumber[]; nhb: IndexNumber[] }[], label: (p: IndexNumber) => string, cap = 6): Direction | null {
  for (const measure of ["rbi_hpi", "nhb_residex"] as const) {
    const series = byCity.flatMap((c) => {
      const pts = (measure === "rbi_hpi" ? c.rbi : c.nhb).filter((p) => p.yoy_pct != null).sort((a, b) => pKey(a.period) - pKey(b.period)).slice(-12);
      return pts.length >= 3 ? [{ city: c.city, pts: pts.map((p) => ({ x: label(p), v: p.yoy_pct as number, k: pKey(p.period) })) }] : [];
    }).slice(0, cap);
    if (series.length < 2) continue;
    const axis = new Map<string, number>();
    for (const s of series) for (const p of s.pts) axis.set(p.x, p.k);
    return { measure, xs: [...axis.entries()].sort((a, b) => a[1] - b[1]).map((e) => e[0]), series: series.map((s) => ({ city: s.city, pts: s.pts.map(({ x, v }) => ({ x, v })) })) };
  }
  return null;
}

/** Shared axis for the price range bars: nice ticks up to the highest 90th percentile. */
export function priceAxis(max: number, steps = 4): { max: number; ticks: { v: number; text: string }[] } {
  if (!Number.isFinite(max) || max <= 0) return { max: 1, ticks: [] };
  const raw = max / steps, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p, step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p, ticks: { v: number; text: string }[] = [];
  for (let v = step; ; v += step) { ticks.push({ v, text: rupeeShort(v) }); if (v >= max) break; }
  return { max: ticks[ticks.length - 1].v, ticks };
}

export type Coverage = { withData: string[]; withoutCount: number };
/** Cities of the state with listing data against the state's index cities that do not have it yet. */
export function coverage(rows: AskingRow[], stateCities: string[]): Coverage {
  const withData = [...new Set(rows.map((r) => r.city))].sort();
  const have = new Set(withData.map(slugify));
  return { withData, withoutCount: new Set(stateCities.map(slugify)).size - [...new Set(stateCities.map(slugify))].filter((s) => have.has(s)).length };
}
