/* Reduce a city's asking-rate rows (lib/api MarketRate) to what each panel draws. Pure: no I/O, no feed or site names. Asking rates, never prices paid. */
import type { MarketRate } from "@/lib/api";

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
/** Sortable key for "Sep 2026", "Jul-Sep 2025", "Jul-Sep'25": year*12 + the (last) month named. NaN when the label is not a period. */
export function periodKey(p: string): number {
  const y = /(\d{4})/.exec(p)?.[1] ?? (/'(\d{2})/.exec(p)?.[1] ? `20${/'(\d{2})/.exec(p)![1]}` : "");
  const mons = [...p.toLowerCase().matchAll(/[a-z]{3}/g)].map((m) => MONTHS.indexOf(m[0])).filter((i) => i >= 0);
  return y && mons.length ? Number(y) * 12 + mons[mons.length - 1] : NaN;
}
const byKey = (a: MarketRate, b: MarketRate) => periodKey(a.period) - periodKey(b.period);
const apartment = (s: string) => /apartment/i.test(s) || s === "";

/** Locality rate ladder: one row per locality (apartments), highest average first. */
export function ladder(rows: MarketRate[], top = 12) {
  return rows.filter((r) => r.kind === "locality_rate" && apartment(r.segment) && r.avg != null && r.low != null && r.high != null)
    .sort((a, b) => b.avg! - a.avg!).slice(0, top);
}
/** Quarter-on-quarter movers: biggest rises and falls among localities that state a change. */
export function movers(rows: MarketRate[], n = 6) {
  const m = rows.filter((r) => r.kind === "locality_rate" && apartment(r.segment) && r.change_pct != null);
  return { up: [...m].sort((a, b) => b.change_pct! - a.change_pct!).filter((r) => r.change_pct! > 0).slice(0, n),
           down: [...m].sort((a, b) => a.change_pct! - b.change_pct!).filter((r) => r.change_pct! < 0).slice(0, n) };
}
/** Rate history for the localities with the longest history and highest latest rate: [{locality, pts:[{x,v}] oldest first}]. */
export function histories(rows: MarketRate[], top = 4) {
  const by = new Map<string, MarketRate[]>();
  for (const r of rows.filter((x) => x.kind === "locality_series" && apartment(x.segment) && x.avg != null && Number.isFinite(periodKey(x.period)))) (by.get(r.locality) ?? by.set(r.locality, []).get(r.locality)!).push(r);
  return [...by.entries()].map(([locality, rs]) => ({ locality, pts: rs.sort(byKey).map((r) => ({ x: r.period, v: r.avg! })) }))
    .filter((h) => h.pts.length > 1).sort((a, b) => b.pts.length - a.pts.length || b.pts[b.pts.length - 1].v - a.pts[a.pts.length - 1].v).slice(0, top);
}
export const cityRates = (rows: MarketRate[]) => rows.filter((r) => r.kind === "city_rate" && r.avg != null && Number.isFinite(periodKey(r.period))).sort(byKey);
export const typeRates = (rows: MarketRate[]) => rows.filter((r) => (r.kind === "type_rate" || r.kind === "status_rate") && r.avg != null);
export const microRates = (rows: MarketRate[]) => rows.filter((r) => r.kind === "micro_rate" && r.avg != null).sort((a, b) => b.avg! - a.avg!);
export const projectRates = (rows: MarketRate[], n = 10) => rows.filter((r) => r.kind === "project_rate" && r.avg != null).sort((a, b) => b.avg! - a.avg!).slice(0, n);
const UNIT_ORDER = ["studio", "1 bhk", "2 bhk", "3 bhk", "4 bhk"];
export const rents = (rows: MarketRate[]) => rows.filter((r) => r.kind === "rent_unit" && r.avg != null).sort((a, b) => UNIT_ORDER.indexOf(a.segment.toLowerCase()) - UNIT_ORDER.indexOf(b.segment.toLowerCase()));

/** Asking rate by property class, city-wide (listing_rate rows with no locality), highest median first. low/high are the 25th and 75th percentile. */
export const classRates = (rows: MarketRate[]) => rows.filter((r) => r.kind === "listing_rate" && r.locality === "" && r.avg != null).sort((a, b) => b.avg! - a.avg!);
/** The same, for one locality's name (matched by the caller). */
export const classRatesFor = (rows: MarketRate[], locality: string) => rows.filter((r) => r.kind === "listing_rate" && r.locality === locality && r.avg != null).sort((a, b) => b.avg! - a.avg!);
