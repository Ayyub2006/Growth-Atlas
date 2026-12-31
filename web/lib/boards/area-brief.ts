/** Pure computations behind the Bopal area brief (numbers the page shows next to every chart). No React, no I/O: tested in tests/unit/area-brief.test.ts.
 *  Honesty rules: a window with no data says so, a city series is never presented as an area series, an asking ratio is called indicative. */
import type { IndexNumber, MarketCard } from "@/lib/api";

export type Card = Pick<MarketCard, "listing_type" | "segment" | "ptype" | "area_basis" | "price_unit" | "low" | "high" | "typical_low" | "typical_high" | "n_listings" | "price_as_of">;
export type YearCount = { key: number | string; projects: number };
export type RangeRow = { label: string; n: number; low: number; high: number; tl: number | null; th: number | null; asOf: string | null };

const LABEL: Record<string, string> = { flat: "Flat", house: "House or villa", plot: "Plot", office: "Office", shop: "Shop" };

/** One row per property type that has a range (low and high), from the cards of one listing type + segment + price unit. */
export function rangeRows(cards: Card[], listing: "sale" | "rent", segment: "residential" | "commercial", ptypes: string[], unit: Card["price_unit"], basis?: string): RangeRow[] {
  const rows: RangeRow[] = [];
  for (const p of ptypes) {
    const c = cards.find((x) => x.listing_type === listing && x.segment === segment && x.ptype === p && x.price_unit === unit && (basis ? x.area_basis === basis : x.area_basis === "unknown" || unit === "total" || unit === "per_month"));
    if (!c || c.low == null || c.high == null) continue;
    const typical = c.typical_low != null && c.typical_high != null;
    rows.push({ label: LABEL[p] ?? p, n: c.n_listings ?? 0, low: c.low, high: c.high, tl: typical ? c.typical_low : null, th: typical ? c.typical_high : null, asOf: c.price_as_of });
  }
  return rows;
}

const total = (ys: YearCount[], pick: (y: number) => boolean) => ys.reduce((a, y) => (Number.isFinite(Number(y.key)) && pick(Number(y.key)) ? a + y.projects : a), 0);

export type Window = { years: 1 | 3 | 5 | 10; from: number; to: number; started: number; stockThen: number; stockNow: number; declaredDone: number };
/** Calendar windows ending this year: declared starts inside the window, registered stock before it vs now, declared completions up to now (never future years). */
export function developmentWindows(starts: YearCount[], done: YearCount[], yNow: number): Window[] {
  return ([1, 3, 5, 10] as const).map((n) => {
    const from = yNow - n + 1;
    return {
      years: n, from, to: yNow,
      started: total(starts, (y) => y >= from && y <= yNow),
      stockThen: total(starts, (y) => y < from),
      stockNow: total(starts, (y) => y <= yNow),
      declaredDone: total(done, (y) => y >= from && y <= yNow),
    };
  });
}

/** Change of a quarterly city index over N years (4N quarters back). Too short a series says where it begins instead of inventing a figure. */
export function indexChange(pts: IndexNumber[], years: number): { pct: number | null; from?: string; to?: string; note?: string } {
  const i = pts.length - 1 - 4 * years;
  if (i < 0 || pts.length === 0) return { pct: null, note: pts.length ? `series begins ${pts[0].period}` : "no series" };
  const a = pts[i].value, b = pts[pts.length - 1].value;
  return { pct: ((b - a) / a) * 100, from: pts[i].period, to: pts[pts.length - 1].period };
}

const mid = (c: Card | null) => (c && c.typical_low != null && c.typical_high != null ? (c.typical_low + c.typical_high) / 2 : null);
/** Asking rent x 12 over asking price, from the two typical-band midpoints. Indicative only: different homes, asking not achieved. */
export function rentToPrice(rent: Card | null, buy: Card | null): number | null {
  const r = mid(rent), b = mid(buy);
  return r != null && b != null && b > 0 ? (r * 12) / b : null;
}

export type GrowthW = "1" | "3" | "5";
type GrowthIn = { slug: string; started: Record<GrowthW, number>; before: Record<GrowthW, number> };
/** Supply growth per area: declared starts in the window over the projects registered before it. Bases under `minBase` are counted (thin), not ranked. */
export function rankGrowth<T extends GrowthIn>(rows: T[], w: GrowthW, minBase: number, top: number): { ranked: (T & { pct: number })[]; thin: number } {
  const ok = rows.filter((r) => r.before[w] >= minBase && r.started[w] > 0).map((r) => ({ ...r, pct: (r.started[w] / r.before[w]) * 100 }));
  ok.sort((a, b) => b.pct - a.pct || b.started[w] - a.started[w]);
  return { ranked: ok.slice(0, top), thin: rows.filter((r) => r.before[w] < minBase && r.started[w] > 0).length };
}
