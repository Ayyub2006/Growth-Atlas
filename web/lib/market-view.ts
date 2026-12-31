import type { MarketCard } from "./api";
import type { Band } from "@/components/atlas/BandChart";

const TYPE: Record<string, string> = { flat: "Flat", house: "House", plot: "Plot", office: "Office", shop: "Shop", showroom: "Showroom", warehouse: "Warehouse", commercial_land: "Commercial land", other_commercial: "Other commercial" };
const BASIS: Record<string, string> = { carpet: "carpet area", built_up: "built-up area", super_built_up: "super built-up area", unknown: "" };

export type MarketGroup = { id: string; title: string; takeaway: string; tone: "teal" | "coral" | "amber" | "indigo"; unit: "inr" | "inr_month"; perSqft: boolean; rows: Band[]; n: number; asOf: string | null };

const label = (c: MarketCard, withBasis: boolean) => `${TYPE[c.ptype] ?? c.ptype}${withBasis && BASIS[c.area_basis] ? `, ${BASIS[c.area_basis]}` : ""}`;
const row = (c: MarketCard, withBasis: boolean): Band => ({ label: label(c, withBasis), low: c.low as number, high: c.high as number, n: c.n_listings, tLow: c.typical_low, tHigh: c.typical_high, wide: c.wide_spread });
const latest = (cards: MarketCard[]) => cards.map((c) => c.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;

/** Group a place's market cards into the blocks a visitor reads: buy total, buy per sqft by area basis, rent per month, rent per sqft, commercial. */
export function marketGroups(cards: MarketCard[], where: string): MarketGroup[] {
  const ok = cards.filter((c) => c.tier === "range" && c.low !== null && c.high !== null);
  const mk = (id: string, title: string, takeaway: string, tone: MarketGroup["tone"], unit: MarketGroup["unit"], perSqft: boolean, pick: (c: MarketCard) => boolean, withBasis: boolean): MarketGroup | null => {
    const cs = ok.filter(pick);
    if (cs.length === 0) return null;
    return { id, title, takeaway, tone, unit, perSqft, rows: cs.map((c) => row(c, withBasis)), n: cs.reduce((a, c) => a + (c.n_listings ?? 0), 0), asOf: latest(cs) };
  };
  return [
    mk("buy-total", `Buy in ${where}: total price`, "Asking prices to buy, by property type. Thick bar: typical; thin line: the full range seen.", "teal", "inr", false, (c) => c.listing_type === "sale" && c.segment === "residential" && c.price_unit === "total", false),
    mk("buy-sqft", `Buy in ${where}: price per sqft`, "Per square foot, kept apart by how the area is measured. Carpet and super built-up are never mixed.", "teal", "inr", true, (c) => c.listing_type === "sale" && c.segment === "residential" && c.price_unit === "per_sqft", true),
    mk("rent-month", `Rent in ${where}: per month`, "Monthly asking rent by property type, shown beside the purchase ranges.", "coral", "inr_month", false, (c) => c.listing_type === "rent" && c.segment === "residential" && c.price_unit === "per_month", false),
    mk("rent-sqft", `Rent in ${where}: per sqft per month`, "Monthly rent per square foot, by area measure.", "coral", "inr_month", true, (c) => c.listing_type === "rent" && c.segment === "residential" && c.price_unit === "per_sqft_per_month", true),
    mk("commercial-buy", `Commercial in ${where}: buy`, "Offices, shops and warehouses for sale, as total price. Compare only within one type.", "indigo", "inr", false, (c) => c.segment === "commercial" && c.listing_type === "sale" && c.price_unit === "total", false),
    mk("commercial-rent", `Commercial in ${where}: rent per month`, "Commercial space for rent, per month.", "amber", "inr_month", false, (c) => c.segment === "commercial" && c.listing_type === "rent" && c.price_unit === "per_month", false),
  ].filter((g): g is MarketGroup => g !== null);
}
