import { pct } from "./format";

type Dated = { name: string; yoy: number | null; period: string };

/** The one quarter every measured row shares, or null when they differ (or none has a date). Rows without a value are ignored. */
export function commonPeriod(rows: Dated[]): string | null {
  const seen = new Set(rows.filter((r) => r.yoy !== null).map((r) => r.period.trim()));
  return seen.size === 1 && [...seen][0] ? [...seen][0] : null;
}

/** Map tip for an NHB city: always names the city's own observed quarter (or says it is not stated). */
export const nhbTip = (c: Dated): string => `${c.name}: ${pct(c.yoy ?? 0)} over the year (NHB RESIDEX, ${c.period.trim() || "quarter not stated"}, lender valuations)`;

/** Ranking subtitle for the NHB source: names the shared quarter, or says the quarters differ and where to find each one. */
export function nhbSubtitle(rows: Dated[]): string {
  const base = "NHB RESIDEX (lender valuations, four-quarter moving average)";
  const p = commonPeriod(rows);
  return p
    ? `${base}, ${p} against a year earlier, derived from index values.`
    : `${base}, each city's own quarter against the same quarter a year earlier, derived from index values. Cities are not all measured in the same quarter: each city's quarter is shown beside its row and on its map tip.`;
}

/** The note beside a ranked NHB row: empty when every row shares the subtitle's quarter, else the row's own quarter (or "quarter not stated"), so a number never loses its date even for a city with no map point. */
export function nhbRowNote(rows: Dated[], c: Dated): string | undefined {
  if (commonPeriod(rows) !== null) return undefined;
  return c.period.trim() || "quarter not stated";
}

/** Growth colour classes s1..s5, in order; the same bins the India map uses. */
export const GROWTH_BIN_LABELS = ["Below 0%", "0 to 5%", "5 to 10%", "10 to 20%", "20% and above"];
