import { dmy, inr } from "@/lib/format";
/** RERA projects registered by state (MoHUA annexure as on 17 Mar 2025). Bins on projects; a source "--" (not reported) and
 *  a reported 0 both get no bin, but they are labelled differently. */
export const RERA_BINS = [
  { label: "1–499", min: 1, max: 499 }, { label: "500–1,999", min: 500, max: 1999 }, { label: "2,000–4,999", min: 2000, max: 4999 },
  { label: "5,000–14,999", min: 5000, max: 14999 }, { label: "15,000+", min: 15000, max: Infinity },
] as const;
export const reraBin = (n: number | null | undefined): number | null => {
  if (!n) return null;
  const i = RERA_BINS.findIndex((b) => n >= b.min && n <= b.max);
  return i < 0 ? null : i;
};

/** The Gujarat aside on the national card: only when the GujRERA export has projects AND a stated date (a failed fetch
 *  must not print "0 projects ... of date not stated"). */
export const gujaratRera = (projects: number, asOf: string | null | undefined): { projects: string; asOf: string } | null =>
  projects > 0 && asOf ? { projects: inr(projects), asOf: dmy(asOf) } : null;
