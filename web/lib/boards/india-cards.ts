/** India board cards from data Atlas already holds (RBI HPI: 18 cities, 17 quarters, base 2022-23 = 100; NHB RESIDEX: 50
 *  cities, latest Mar-2025). Rules: never mix the two indices on one scale; compare them only at the same quarter end;
 *  every figure keeps its own period. Pure functions; the cards render server-side SVG (no chart library). */
type Pt = { period: string; as_of: string; value: number; yoy_pct: number | null };

export function rankYoy(cities: { city: string; yoy_pct: number | null }[]) {
  return cities.filter((c) => c.yoy_pct != null).map((c) => ({ city: c.city, yoy: c.yoy_pct as number })).sort((a, b) => b.yoy - a.yoy || a.city.localeCompare(b.city));
}

export function sparkPath(values: number[], w: number, h: number): string {
  if (values.length < 2) return "";
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  return values.map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * w).toFixed(1)} ${(h - ((v - lo) / span) * h).toFixed(1)}`).join("");
}

export function disagreement(rbi: Record<string, Pt[]>, nhb: { city: string; as_of: string; yoy_pct: number | null }[]) {
  const out: { city: string; rbi: number; nhb: number; gap: number; asOf: string }[] = [];
  for (const n of nhb) {
    if (n.yoy_pct == null) continue;
    const r = rbi[n.city]?.find((p) => p.as_of === n.as_of && p.yoy_pct != null);
    if (r) out.push({ city: n.city, rbi: r.yoy_pct as number, nhb: n.yoy_pct, gap: Math.round((n.yoy_pct - (r.yoy_pct as number)) * 100) / 100, asOf: n.as_of });
  }
  return out.sort((a, b) => Math.abs(b.gap) - Math.abs(a.gap) || a.city.localeCompare(b.city));
}

export function twoCityLines(a: Pt[], b: Pt[], w: number, h: number) {
  const periods = a.map((p) => p.as_of).filter((d) => b.some((q) => q.as_of === d));
  const pa = periods.map((d) => a.find((p) => p.as_of === d)!), pb = periods.map((d) => b.find((p) => p.as_of === d)!);
  const all = [...pa, ...pb].map((p) => p.value);
  const min = Math.min(...all), max = Math.max(...all), span = max - min || 1;
  const line = (ps: Pt[]) => ps.map((p, i) => `${i ? "L" : "M"}${((i / Math.max(1, ps.length - 1)) * w).toFixed(1)} ${(h - ((p.value - min) / span) * h).toFixed(1)}`).join("");
  const pt = (ps: Pt[]) => ps.map((p, i) => ({ x: (i / Math.max(1, ps.length - 1)) * w, y: h - ((p.value - min) / span) * h, period: p.period, value: p.value, yoy: p.yoy_pct }));
  return { a: line(pa), b: line(pb), pa: pt(pa), pb: pt(pb), min, max, labels: pa.map((p) => p.period), last: { a: pa.at(-1)?.value ?? null, b: pb.at(-1)?.value ?? null } };
}

/** CPI (monthly) -> Indian fiscal quarters (Q1 = Apr-Jun) as the quarter-mean, rebased so FY2022-23 averages 100: the RBI
 *  house price index base, so the two lines share one scale. Only complete quarters (3 months) are returned. */
export function cpiQuarterly(months: { year: number; month: number; index: number }[]) {
  const by = new Map<string, { sum: number; n: number; fy: number; q: number }>();
  for (const m of months) {
    const fy = m.month >= 4 ? m.year : m.year - 1, q = m.month >= 4 ? Math.floor((m.month - 4) / 3) + 1 : 4;
    const k = `${fy}-${q}`, e = by.get(k) ?? { sum: 0, n: 0, fy, q };
    e.sum += m.index; e.n += 1; by.set(k, e);
  }
  const qs = [...by.values()].filter((e) => e.n === 3).sort((a, b) => a.fy - b.fy || a.q - b.q);
  const baseQs = qs.filter((e) => e.fy === 2022);
  const base = baseQs.length === 4 ? baseQs.reduce((a, e) => a + e.sum / 3, 0) / 4 : NaN;
  const end = (fy: number, q: number) => [`${fy}-06-30`, `${fy}-09-30`, `${fy}-12-31`, `${fy + 1}-03-31`][q - 1];
  return qs.map((e) => ({ period: `Q${e.q}.${e.fy}-${String((e.fy + 1) % 100).padStart(2, "0")}`, as_of: end(e.fy, e.q), value: ((e.sum / 3) / base) * 100, complete: true }));
}
