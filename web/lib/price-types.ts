// A locality has one price card per property type. The page leads with the flat range when it has one; otherwise with the first
// house or plot range, with the type NAMED; any other type that has a range is listed beside it. Nothing is pooled across types.
import type { PriceNumber } from "./api";
import { formatPriceCue, hasPrice } from "./price";

export type PType = "flat" | "house" | "plot";
const ORDER: PType[] = ["flat", "house", "plot"];
export const PTYPE_NOUN: Record<PType, string> = { flat: "flat", house: "house", plot: "plot" };
export const ptypeLabel = (t: PType): string => t[0].toUpperCase() + t.slice(1);

export type TypedPrices = { primary: { type: PType; price: PriceNumber } | null; others: { type: PType; price: PriceNumber }[] };

export function typedPrices(flat: PriceNumber, byType?: Partial<Record<PType, PriceNumber>>): TypedPrices {
  const all = ORDER.map((t) => ({ type: t, price: t === "flat" ? (byType?.flat ?? flat) : byType?.[t] })).filter((x): x is { type: PType; price: PriceNumber } => !!x.price && hasPrice(x.price));
  return { primary: all[0] ?? null, others: all.slice(1) };
}

/** "House ₹5,600–₹19,900/sqft (indicative) · Plot ₹7,700–₹17,300/sqft" for the other types that have a range. */
export const othersText = (others: TypedPrices["others"]): string => others.map((o) => `${ptypeLabel(o.type)} ${formatPriceCue(o.price)}`).join(" · ");

type Card = { slug: string; price: PriceNumber };
/** The city list cards are the FLAT cards. Return them with `price` replaced by the locality's lead typed range (flat, else house, else plot) so a
 * locality whose only range is a house or plot range is not shown as Tracking in the list, the map tips, the compare tray or the sitemap. */
export function mergeTypedPrices<T extends Card>(flat: T[], house: Card[], plot: Card[]): T[] {
  const h = new Map(house.map((c) => [c.slug, c.price]));
  const pl = new Map(plot.map((c) => [c.slug, c.price]));
  return flat.map((c) => {
    const lead = typedPrices(c.price, { flat: c.price, house: h.get(c.slug), plot: pl.get(c.slug) }).primary;
    return lead && lead.type !== "flat" ? { ...c, price: { ...lead.price, ptype: lead.type } } : c;
  });
}
