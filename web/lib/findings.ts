// "What the data says" on a locality page: 2 or 3 real, dated findings in plain words. Method caveats live on How we calculate.
import type { PriceNumber, YearCount } from "./api";
import { dmy } from "./format";
import { formatPriceCue, hasPrice } from "./price";

type Count = { value: number | null; as_of: string | null };
export type FindingsInput = { name: string; price: PriceNumber; priceType?: "flat" | "house" | "plot"; priceAsOf: string | null; projects: Count; future: Count; startYears: YearCount[]; completionYears: YearCount[] };

/** The year with the most projects (the latest wins a tie), or null when there is no dated count. */
export function peakYear(rows: YearCount[]): { year: number; projects: number } | null {
  let best: { year: number; projects: number } | null = null;
  for (const r of rows) {
    const year = Number(r.key);
    if (!Number.isFinite(year) || r.projects <= 0) continue;
    if (!best || r.projects > best.projects || (r.projects === best.projects && year > best.year)) best = { year, projects: r.projects };
  }
  return best;
}

export function localityFindings(f: FindingsInput): string[] {
  const out: string[] = [];
  if (hasPrice(f.price)) out.push(`${f.priceType && f.priceType !== "flat" ? `${f.priceType[0].toUpperCase()}${f.priceType.slice(1)} asking` : "Asking"} range here: ${formatPriceCue(f.price)}${f.priceAsOf ? `, as of ${dmy(f.priceAsOf)}` : ""}.`);
  if (f.projects.value !== null && f.projects.value > 0) {
    const asOf = f.projects.as_of ? `, as of ${dmy(f.projects.as_of)}` : "";
    out.push(f.future.value !== null ? `${f.projects.value} registered projects are matched to ${f.name}; ${f.future.value} list a future completion date${asOf}.` : `${f.projects.value} registered projects are matched to ${f.name}${asOf}.`);
  }
  const start = peakYear(f.startYears);
  if (start) out.push(`Most registered start dates here fall in ${start.year} (${start.projects} projects).`);
  const done = peakYear(f.completionYears);
  if (done && out.length < 3) out.push(`Declared completion dates cluster in ${done.year} (${done.projects} projects).`);
  if (out.length) return out.slice(0, 3);
  // unknown is not zero: only an explicit 0 says "none"
  return [f.projects.value === 0 ? `No registered project is matched to ${f.name} yet.` : `The project count for ${f.name} is not available yet.`];
}
