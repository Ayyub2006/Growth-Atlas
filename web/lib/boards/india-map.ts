/** India choropleth metric (one stated measure): published price-index MARKETS per state = the named geographies in RBI HPI
 *  or NHB RESIDEX, deduplicated only by identical name within a state. Not "cities": names are the sources' own units and
 *  can overlap (e.g. "Chandigarh" vs "Chandigarh (Tricity)", RBI "Gautam Buddha Nagar" vs NHB "Noida"). Coverage, never prices. */
type IndexCity = { city: string; state?: string | null };

export const INDEX_BINS = [
  { label: "1", min: 1, max: 1 }, { label: "2", min: 2, max: 2 }, { label: "3–4", min: 3, max: 4 },
  { label: "5–9", min: 5, max: 9 }, { label: "10+", min: 10, max: Infinity },
] as const;

export const indexBin = (n: number): number | null => { const i = INDEX_BINS.findIndex((b) => n >= b.min && n <= b.max); return i < 0 ? null : i; };

export function indexCitiesByState(rbi: IndexCity[], nhb: IndexCity[]): Map<string, string[]> {
  const out = new Map<string, Map<string, string>>();
  for (const c of [...rbi, ...nhb]) {
    if (!c.state) continue;
    const key = c.city.trim().toLowerCase();
    const m = out.get(c.state) ?? new Map<string, string>();
    if (!m.has(key)) m.set(key, c.city.trim());
    out.set(c.state, m);
  }
  return new Map([...out].map(([s, m]) => [s, [...m.values()].sort()]));
}
