import type { CivicColony, CivicStation, CivicWard } from "@/lib/api";

/** Wards by 2022 delimitation population, largest first; `top` caps the list. */
export const rankWards = (wards: CivicWard[], top = 15): CivicWard[] => [...wards].sort((a, b) => b.total_population - a.total_population || a.ward_no - b.ward_no).slice(0, top);

export type LineSummary = { line: string; stations: number; first: number | null; last: number | null; underground: number };

/** Metro stations grouped by line: station count, first and latest opening year (null when a source date has no year), underground stations. Most stations first. */
export function byLine(stations: CivicStation[]): LineSummary[] {
  const m = new Map<string, LineSummary>();
  for (const s of stations) {
    const l = m.get(s.line) ?? { line: s.line, stations: 0, first: null, last: null, underground: 0 };
    l.stations += 1;
    if (s.opened_year != null) { l.first = l.first == null ? s.opened_year : Math.min(l.first, s.opened_year); l.last = l.last == null ? s.opened_year : Math.max(l.last, s.opened_year); }
    if (/underground/i.test(s.station_layout)) l.underground += 1;
    m.set(s.line, l);
  }
  return [...m.values()].sort((a, b) => b.stations - a.stations || a.line.localeCompare(b.line));
}

export type Hierarchy = { ac: string; ward: string; wardNo: number; colonies: CivicColony[] };

/** Matched colonies grouped colony -> ward -> assembly constituency, in ward order. */
export function hierarchy(cols: CivicColony[]): Hierarchy[] {
  const m = new Map<number, Hierarchy>();
  for (const c of cols) {
    const h = m.get(c.ward_no) ?? { ac: c.ac_name, ward: c.ward_name, wardNo: c.ward_no, colonies: [] };
    h.colonies.push(c);
    m.set(c.ward_no, h);
  }
  return [...m.values()].sort((a, b) => a.wardNo - b.wardNo);
}
