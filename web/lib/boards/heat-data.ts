/** Heat-map inputs from published cards: typical flat buy price per place (middle-80% band midpoint, else observed range). */
import type { MarketCard } from "@/lib/api";
import { dmy, rupeeShort } from "@/lib/format";
import type { HeatItem } from "./heat";

export type HeatRow = HeatItem & { valueText: string; basis: "typical" | "observed" | null; asOf: string | null };

/** One place: the colour value is the MIDDLE of its flat asking band, typical (middle 80%, 20+ listings) or observed range. */
export function heatItem(name: string, sale: MarketCard | null | undefined, href?: string): HeatRow {
  if (!sale || sale.low == null || sale.high == null)
    return { name, value: null, n: sale?.n_listings ?? 0, href, tip: `${name}: no flat sale range yet`, valueText: "No flat range yet", basis: null, asOf: null };
  const typical = sale.typical_low != null && sale.typical_high != null;
  const lo = typical ? sale.typical_low! : sale.low, hi = typical ? sale.typical_high! : sale.high;
  const text = `${rupeeShort(lo)} – ${rupeeShort(hi)}`;
  const basis = typical ? "typical" : "observed";
  const when = sale.price_as_of ? `, collected through ${dmy(sale.price_as_of)}` : "";
  return { name, href, value: (lo + hi) / 2, n: sale.n_listings ?? 0, tip: `${name}: flat asking ${text} (${basis}), ${sale.n_listings ?? 0} listings${when}`, valueText: text, basis, asOf: sale.price_as_of ?? null };
}

/** Every reviewed place in a universe (e.g. all 27 Gujarat cities), with its card when one exists: none vanishes. */
export const heatUniverse = (names: string[], card: (name: string) => MarketCard | null | undefined, href?: (name: string) => string | undefined): HeatRow[] =>
  names.map((n) => heatItem(n, card(n), href?.(n)));

