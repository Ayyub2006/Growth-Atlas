/** Price tiles: the typical asking range as the headline, the full observed range as labelled detail. Each tile is scaled to its
 *  own full range (buy and rent are never on a shared scale). Pure: the component renders exactly this. */
import type { MarketCard } from "@/lib/api";
import { dmy, inr, rupeeShort } from "@/lib/format";

export type PriceTile = { typical: string; hasTypical: boolean; low: string; high: string; typLeft: number; typWidth: number; n: number; asOf: string | null };

const fmt = (v: number, unit: "total" | "month") => (unit === "total" ? rupeeShort(v) : `₹${inr(v)}`);

export function priceTile(c: MarketCard | null, unit: "total" | "month"): PriceTile | null {
  if (!c || c.low == null || c.high == null || c.high <= 0) return null;
  const hasTypical = c.typical_low != null && c.typical_high != null;
  const tl = hasTypical ? c.typical_low! : c.low, th = hasTypical ? c.typical_high! : c.high;
  const span = Math.max(c.high - c.low, 1);
  const typLeft = Math.round(((tl - c.low) / span) * 100);
  const typWidth = Math.max(2, Math.round(((th - tl) / span) * 100));
  return { typical: `${fmt(tl, unit)} – ${fmt(th, unit)}`, hasTypical, low: fmt(c.low, unit), high: fmt(c.high, unit), typLeft, typWidth, n: c.n_listings ?? 0, asOf: c.price_as_of ?? null };
}

/** The headline label follows the figure: "typical" only for the middle-80% band; a sparse card shows its observed range. */
export function tileTitle(kind: "buy" | "rent", t: PriceTile | null): string {
  const typical = t?.hasTypical ?? true;
  if (kind === "buy") return typical ? "Buy · typical asking price" : "Buy · observed asking range";
  return typical ? "Rent · typical per month" : "Rent · observed asking range per month";
}

/** The evidence line under one measure: its OWN listing count and what the headline figure is. */
export function measureNote(t: PriceTile | null, limited = false, asOf?: string | null): string {
  if (!t) return "";
  asOf = asOf === undefined ? t.asOf : asOf; // default: the tile's own card date, never a page-wide date
  const n = `${inr(t.n)} listing${t.n === 1 ? "" : "s"}`;
  const when = asOf ? ` · collected through ${dmy(asOf)}` : "";
  if (limited) return `Limited evidence · ${n} · observed range${when}`;
  return `${n} · ${t.hasTypical ? "middle 80%" : "observed range"}${when}`;
}
