/** Shared helpers for boards that show market cards: pick a card, print a range, place it on a band axis. */
import type { MarketCard } from "@/lib/api";
import { inr, rupeeShort } from "@/lib/format";
import { axis, span, type Span } from "@/lib/tpl";

export const NONE: Span = { left: "0%", width: "0%" };
export function pick(cards: MarketCard[], lt: "sale" | "rent", ptype: string, unit: MarketCard["price_unit"], basis?: string, segment: MarketCard["segment"] = "residential") {
  return cards.find((c) => c.listing_type === lt && c.segment === segment && c.ptype === ptype && c.price_unit === unit && (basis ? c.area_basis === basis : true) && c.low != null && c.high != null) ?? null;
}
/** the typical band when there is one (n >= 20), else the full range; never one invented price */
export function rangeText(c: MarketCard | null, unit: "total" | "month" | "sqft"): string {
  if (!c || c.low == null || c.high == null) return "No range yet";
  const lo = c.typical_low ?? c.low, hi = c.typical_high ?? c.high;
  if (unit === "total") return `${rupeeShort(lo)} – ${rupeeShort(hi)}`;
  if (unit === "month") return `₹${inr(lo)} – ₹${inr(hi)}`;
  return `₹${inr(lo)} – ₹${inr(hi)}`;
}
export const bars = (cards: (MarketCard | null)[]) => {
  const ax = axis(cards.flatMap((c) => (c ? [c.low ?? 0, c.high ?? 0] : [])));
  return (c: MarketCard | null) => ({
    full: c && c.low != null && c.high != null ? span(c.low, c.high, ax) : NONE,
    typ: c && c.typical_low != null && c.typical_high != null ? span(c.typical_low, c.typical_high, ax) : NONE,
  });
};
export const latestOf = (cards: (MarketCard | null)[]) => cards.map((c) => c?.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;
