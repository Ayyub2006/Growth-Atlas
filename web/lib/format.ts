// Display formatting. The API sends raw numbers; grouping, dates and period labels are done here.
export const MISSING = "Tracking this area";

/** Indian digit grouping: 1234567 -> 12,34,567. */
export function inr(n: number): string {
  const s = String(Math.round(n));
  if (s.length <= 3) return s;
  return s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3);
}

export function money(n: number): string {
  if (n >= 1e7) return "₹" + (n / 1e7).toFixed(2).replace(/\.?0+$/, "") + " Cr";
  return "₹" + (n / 1e5).toFixed(n >= 1e6 ? 1 : 2).replace(/\.?0+$/, "") + " L";
}

export const pct = (v: number): string => (v > 0 ? "+" : "") + v.toFixed(1) + "%";

/** A count that is unknown (null) is never shown as 0. */
export const count = (v: number | null): string => (v === null ? "not known" : inr(v));

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** ISO date -> "24 Nov 2026" with no timezone shift (the string is read, not parsed as an instant). */
export function dmy(iso: string | null): string {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : "date not stated";
}

/** "Q1.2026-27" -> "Q1 FY2026–27". The provisional flag comes from the API, never from a suffix. */
export function fmtPeriod(period: string, provisional: boolean): string {
  const m = period.match(/^Q(\d)\.(\d{4})-(\d{2})$/);
  const base = m ? `Q${m[1]} FY${m[2]}–${m[3]}` : period;
  return provisional ? `${base} (provisional)` : base;
}

/** Short axis tick: "Q1.2026-27" -> "Q1 ’27"; provisional gets an asterisk. */
export function shortPeriod(period: string, provisional: boolean): string {
  const m = period.match(/^Q(\d)\.\d{4}-(\d{2})$/);
  const base = m ? `Q${m[1]} ’${m[2]}` : period;
  return provisional ? base + "*" : base;
}

export const slugify = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

/** How a year-on-year figure came about; the label is shown beside it, never dropped. */
export function yoyLabel(p: { yoy_basis?: "published" | "derived_from_index"; scope?: string }): string | null {
  const basis = p.yoy_basis ?? (p.scope === "india" ? undefined : "derived_from_index");
  if (basis === "published") return "published by the source";
  if (basis === "derived_from_index") return "derived from index values";
  return null;
}

/** Compact rupee amount for a band label: 19 L, 5.7 Cr, 28,800. Rounded outward callers pass already-rounded numbers. */
export function rupeeShort(n: number): string {
  if (n >= 1e7) return "₹" + (n / 1e7).toFixed(n >= 1e8 ? 0 : 1).replace(/\.0$/, "") + " Cr";
  if (n >= 1e5) return "₹" + (n / 1e5).toFixed(n >= 1e6 ? 1 : 2).replace(/\.?0+$/, "") + " L";
  return "₹" + inr(n);
}

/** ₹ crore -> "x.xx" lakh crore (1 lakh crore = 1,00,000 crore). */
export const lakhCrore = (crore: number): string => (crore / 100000).toFixed(2);
