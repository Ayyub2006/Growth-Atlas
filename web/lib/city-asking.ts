/* City-level asking-price blocks from the published city_listing_summary (source listings, per source and capture date).
   Apartments are the headline slice; "all residential types" is shown as a labelled mix. Never an area claim: this dataset is city-level. */
import type { AskingCoverage, AskingRow, CityAskingData } from "@/lib/api";
import { STALE_DAYS, ageDays } from "@/lib/city-dataset";
import { portalLabel } from "@/lib/portal-label";

export type AskingBand = { label: string; low: number; high: number; n: number; note: string }; // low/high = 10th/90th percentile; the real extremes are not in this dataset
export type AskingBlock = { id: string; title: string; takeaway: string; unit: "inr" | "inr_month"; tone: "teal" | "coral"; source: string; asOf: string; rows: AskingBand[]; basis: string };

const BHK = ["1", "2", "3", "4", "5+"];
const num = (v: number | string) => Number(v);
const money = (v: number, unit: "inr" | "inr_month") => (unit === "inr_month" ? `₹${Math.round(v).toLocaleString("en-IN")}` : v >= 1e7 ? `₹${+(v / 1e7).toFixed(2)} Cr` : `₹${+(v / 1e5).toFixed(1)} L`);

function band(r: AskingRow, label: string, unit: "inr" | "inr_month"): AskingBand {
  const p10 = num(r.price_p10), p90 = num(r.price_p90);
  return { label, low: p10, high: p90, n: r.n, note: money(num(r.price_median), unit) };
}

export function askingBlocks(d: CityAskingData | null, name: string, now: Date = new Date()): AskingBlock[] {
  if (!d || d.rows.length === 0) return [];
  const out: AskingBlock[] = [];
  const keys = [...new Set(d.rows.map((r) => `${r.source_platform}|${r.transaction_type}`))].sort((a, b) => (a.endsWith("|Sale") === b.endsWith("|Sale") ? a.localeCompare(b) : a.endsWith("|Sale") ? -1 : 1)); // buying first, then renting
  for (const k of keys) {
    const [rawSource, tx] = k.split("|") as [string, "Sale" | "Rent"];
    const source = rawSource; const shown = portalLabel(rawSource);
    const mine = d.rows.filter((r) => r.source_platform === source && r.transaction_type === tx && r.property_type === "Residential");
    const asOf = mine.map((r) => r.as_of).sort().pop();
    if (!asOf) continue;
    const day = mine.filter((r) => r.as_of === asOf);
    const unit = tx === "Rent" ? "inr_month" : "inr";
    const rows: AskingBand[] = [];
    for (const b of BHK) {
      const r = day.find((x) => x.sub_type === "Apartment" && x.bedrooms === b);
      if (r) rows.push(band(r, `${b} BHK apartments`, unit));
    }
    const mix = day.find((x) => x.sub_type === "all" && x.bedrooms === "all");
    if (mix) rows.push(band(mix, "All residential types (a mix: apartments, houses, villas, floors, PG)", unit));
    if (rows.length === 0) continue;
    const cov = (d.coverage ?? []).filter((c: AskingCoverage) => c.source_platform === source && c.transaction_type === tx && c.as_of === asOf);
    const total = cov.reduce((a, c) => a + c.rows_total, 0), used = cov.reduce((a, c) => a + c.rows_used, 0);
    out.push({
      id: `asking-${shown.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${tx.toLowerCase()}`,
      title: `${name}: asking ${tx === "Sale" ? "prices to buy" : "rents per month"}, ${shown}`,
      takeaway: `${tx === "Sale" ? "Middle 80% of asking prices" : "Middle 80% of asking rents"} by home size, ${shown} listings captured on one day. City-level, not an area.`,
      unit, tone: tx === "Sale" ? "teal" : "coral", source: shown, asOf, rows,
      basis: `${shown} listings captured ${asOf}; the band is the 10th to 90th percentile of asking ${tx === "Sale" ? "prices" : "rents"}, each row needs at least 5 listings (n shown).${total ? ` ${used.toLocaleString("en-IN")} of ${total.toLocaleString("en-IN")} ${tx.toLowerCase()} listings captured this day passed the data checks; n is a listing count, not source coverage.` : ""} Asking prices, not sale prices; no area is implied.${(() => { const a = ageDays(asOf, now); return a !== null && a > STALE_DAYS ? ` Older snapshot: captured ${a} days ago; shown as it is, so judge its relevance.` : ""; })()}`,
    });
  }
  return out;
}

/** One sentence for the page description when summaries exist (never when they do not). */
export function askingDescription(blocks: AskingBlock[]): string {
  if (blocks.length === 0) return "";
  const sources = [...new Set(blocks.map((b) => b.source))].join(" and ");
  const sale = blocks.find((b) => b.id.endsWith("-sale"));
  const apt = sale?.rows.find((r) => /apartments$/.test(r.label));
  const span = apt ? ` (e.g. ${apt.label} ${money(apt.low, "inr")} to ${money(apt.high, "inr")})` : "";
  return ` City-level asking-price ranges from ${sources} listings${span}, dated and labelled by source.`;
}
