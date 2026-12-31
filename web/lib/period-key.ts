/** Chronological sort key for index period labels. NHB RESIDEX uses "Mar-2025" (month-year), RBI uses "Q1.2026-27" or ISO dates;
 *  a lexicographic sort would put "Sep-2024" after "Mar-2025". Returns YYYYMM, or null when the label is not understood. */
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
export function periodKey(label: string | null | undefined): number | null {
  if (!label) return null;
  const my = label.match(/^([A-Za-z]{3})[a-z]*[-\s](\d{4})$/);
  if (my) { const m = MONTHS.indexOf(my[1].toLowerCase()); return m < 0 ? null : Number(my[2]) * 100 + m + 1; }
  const iso = label.match(/^(\d{4})-(\d{2})/);
  return iso ? Number(iso[1]) * 100 + Number(iso[2]) : null;
}
/** The latest period by time (labels whose key is unknown are ignored). */
export const latestPeriod = (labels: string[]): string | null =>
  labels.filter((l) => periodKey(l) != null).sort((a, b) => periodKey(a)! - periodKey(b)!).pop() ?? null;
