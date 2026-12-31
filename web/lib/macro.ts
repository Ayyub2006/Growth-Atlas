/* Reduce national and state housing-finance points (lib/api MacroPoint) to what each panel draws. Pure: no I/O. Every figure keeps the source's own period. */
import type { MacroPoint } from "@/lib/api";

const MON = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
/** Sortable key for the period styles in these tables: 2008-04-26, 2008-09, 2024-2025, FY 2024-25, Mar 2025, 31 Mar 2026, Q1 2026-27. NaN when unreadable. */
export function periodKey(p: string): number {
  const iso = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(p.trim());
  if (iso && Number(iso[2]) <= 12) return Number(iso[1]) * 12 + Number(iso[2]) - 1 + (iso[3] ? Number(iso[3]) / 40 : 0);
  const cq = /^Q([1-4]) (\d{4})$/.exec(p.trim());
  if (cq) return Number(cq[2]) * 12 + Number(cq[1]) * 3 - 1;
  const fy = /(\d{4})-(\d{2,4})/.exec(p);
  const mon = MON.indexOf((/\b([A-Za-z]{3})[a-z]*\b/.exec(p.replace(/^Q\d|^FY|^H\d/i, ""))?.[1] ?? "").toLowerCase());
  const y4 = /\b(\d{4})\b/.exec(p);
  if (fy) {
    const end = Number(fy[2].length === 2 ? `${fy[1].slice(0, 2)}${fy[2]}` : fy[2]);
    const q = /^Q(\d)/i.exec(p), h = /^H(\d)/i.exec(p);
    return end * 12 + (q ? Number(q[1]) : h ? Number(h[1]) * 6 : 12) * (q ? 3 : 1) - 12;
  }
  if (y4 && mon >= 0) return Number(y4[1]) * 12 + mon;
  return NaN;
}
const byPeriod = (a: MacroPoint, b: MacroPoint) => periodKey(a.period) - periodKey(b.period);

export const pick = (rows: MacroPoint[], dataset: string, series?: string, grp?: string) =>
  rows.filter((r) => r.dataset === dataset && (series == null || r.series === series) && (grp == null || r.grp === grp));
/** One series, oldest first (points whose period cannot be read are dropped). */
export const line = (rows: MacroPoint[], dataset: string, series: string, grp?: string) =>
  pick(rows, dataset, series, grp).filter((r) => Number.isFinite(periodKey(r.period))).sort(byPeriod);
/** The newest period present in a set of points. */
export function latest(rows: MacroPoint[]): string | null {
  const ok = rows.filter((r) => Number.isFinite(periodKey(r.period))).sort(byPeriod);
  return ok.length ? ok[ok.length - 1].period : null;
}
/** Rows at one period, biggest first. */
export const ranked = (rows: MacroPoint[], period: string, key: "value" | "value2" = "value") =>
  rows.filter((r) => r.period === period && r[key] != null).sort((a, b) => (b[key] as number) - (a[key] as number));
/** Growth in percent between the first and last point of a line; null when there are fewer than two or the first is not positive. */
export function growthPct(pts: MacroPoint[]): number | null {
  return pts.length > 1 && pts[0].value > 0 ? ((pts[pts.length - 1].value - pts[0].value) / pts[0].value) * 100 : null;
}
/** Rate-style series: keep only the points where the value changed (policy rates are a step function). */
export const changes = (pts: MacroPoint[]) => pts.filter((p, i) => i === 0 || p.value !== pts[i - 1].value);

/** A step series (policy rates) as one point per calendar year, the last known value carried forward from its first year to `to` (default: the last change). */
export function yearly(pts: MacroPoint[], to?: number): { x: string; v: number }[] {
  if (!pts.length) return [];
  const y = (p: MacroPoint) => Number(p.period.slice(0, 4));
  const end = to ?? y(pts[pts.length - 1]);
  const out: { x: string; v: number }[] = [];
  let cur = pts[0].value, i = 0;
  for (let yr = y(pts[0]); yr <= end; yr++) {
    while (i < pts.length && y(pts[i]) <= yr) cur = pts[i++].value;
    out.push({ x: String(yr), v: cur });
  }
  return out;
}
/** The shared category axis of several series: every label once, oldest first (labels that are years or readable periods). */
export function axis(...lists: string[][]): string[] {
  const k = (s: string) => (Number.isFinite(periodKey(s)) ? periodKey(s) : Number(s));
  return [...new Set(lists.flat())].sort((a, b) => k(a) - k(b));
}
