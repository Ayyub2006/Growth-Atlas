// The ONE place a price becomes text. Atlas never shows ONE price: a range is two numbers, anything else (including a
// null or a zero) is the tracking copy. A retired "figure" tier (stale data from before range-only) is shown as a +-5% range.
import type { PriceNumber } from "./api";
import { inr, MISSING } from "./format";

type PriceLike = Pick<PriceNumber, "tier" | "value" | "low" | "high"> & { indicative?: boolean; status_reasons?: string[] };
const real = (n: number | null | undefined): n is number => typeof n === "number" && Number.isFinite(n) && n > 0;

export function formatPrice(p: PriceLike | null | undefined): string {
  if (!p) return MISSING;
  if (p.tier === "figure" && real(p.value)) return `₹${inr(Math.floor((p.value * 0.95) / 100) * 100)}–₹${inr(Math.ceil((p.value * 1.05) / 100) * 100)}/sqft`;
  if (p.tier === "range" && real(p.low) && real(p.high)) return `₹${inr(p.low)}–₹${inr(p.high)}/sqft`;
  return MISSING;
}

/** True when formatPrice would print a number. */
export const hasPrice = (p: PriceLike | null | undefined): boolean => formatPrice(p) !== MISSING;

/** formatPrice plus ONE short cue: "wide range" where the prices we hold vary widely, else "indicative" where the range rests on limited data or an area measure that is not stated. */
export function formatPriceCue(p: PriceLike | null | undefined): string {
  const t = formatPrice(p);
  if (t === MISSING || !p) return t;
  const cue = p.status_reasons?.includes("prices_vary_widely") ? "wide range" : p.indicative ? "indicative" : null;
  return cue ? `${t} (${cue})` : t;
}

/** For lists and maps that show ONE price per locality: formatPriceCue with the property type named when it is a house or plot range
 * (a flat range stays unprefixed). The card's `ptype` says which type its price is. */
export function formatPriceTyped(p: (PriceLike & { ptype?: string | null }) | null | undefined): string {
  const t = formatPriceCue(p);
  if (t === MISSING || !p?.ptype || p.ptype === "flat") return t;
  return `${p.ptype[0].toUpperCase()}${p.ptype.slice(1)} ${t}`;
}
