/* Pure helpers for the advertiser analytics page (kept out of the component so they are unit-tested). Days are IST calendar days. */
export type Preset = "7" | "28" | "90" | "custom";
export type Metric = { previous: number | null; change: number | null; change_pct: number | null };
export type DayRow = { day: string; served: number; viewable: number; clicks: number; form_starts: number; leads: number; ctr: number | null };
export type Breakdown = { served: number; viewable: number; clicks: number; leads: number; ctr: number | null };
export type Analytics = {
  from: string; to: string; previous: { from: string; to: string };
  totals: { served: number; viewable: number; clicks: number; form_starts: number; leads: number; ctr: number | null };
  change: Record<"served" | "viewable" | "clicks" | "form_starts" | "leads" | "ctr", Metric>;
  daily: DayRow[];
  creatives: (Breakdown & { ad_id: number; headline: string | null })[];
  pages: (Breakdown & { page_path: string })[];
  billing: { status: string; message: string };
  note: string;
};

const isoDay = (d: Date) => d.toISOString().slice(0, 10);

/** Today in IST as YYYY-MM-DD (the server counts IST days). */
export const todayIst = (now: Date = new Date()): string => isoDay(new Date(now.getTime() + 5.5 * 3_600_000));

/** The last `days` days ending today (inclusive), e.g. 7 days on 2027-01-20 is 2027-01-14 to 2027-01-20. */
export function presetRange(days: number, today: string): { from: string; to: string } {
  const end = new Date(`${today}T00:00:00Z`);
  return { from: isoDay(new Date(end.getTime() - (days - 1) * 86_400_000)), to: today };
}

/** "12.5%" from a fraction, or "n/a" when there is nothing to divide by (never a made-up zero). */
export const pctText = (f: number | null): string => (f === null ? "n/a" : `${(f * 100).toFixed(2)}%`);

/** "+300.0%", "-12.5%", or "no earlier data" when the previous period had none to compare with. */
export function changeText(m: Metric | undefined, kind: "count" | "ctr" = "count"): string {
  if (!m || m.change === null) return "no earlier data";
  if (kind === "ctr") return `${m.change >= 0 ? "+" : ""}${(m.change * 100).toFixed(2)} points`;
  if (m.change_pct === null) return m.change === 0 ? "no change" : `${m.change > 0 ? "+" : ""}${m.change.toLocaleString("en-IN")} (earlier: 0)`;
  return `${m.change_pct >= 0 ? "+" : ""}${m.change_pct.toFixed(1)}%`;
}

/** SVG polyline points for a series scaled into a w x h box (y grows downward); a flat zero series sits on the baseline. */
export function linePoints(values: number[], w: number, h: number, max: number): string {
  if (!values.length) return "";
  const top = max > 0 ? max : 1;
  return values.map((v, i) => `${values.length === 1 ? w / 2 : (i / (values.length - 1)) * w},${(h - (v / top) * h).toFixed(1)}`).join(" ");
}
