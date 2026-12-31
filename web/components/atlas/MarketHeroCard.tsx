import BandChart from "@/components/atlas/BandChart";
import { dmy, inr } from "@/lib/format";
import type { MarketCard, MarketPage } from "@/lib/api";

const pick = (cards: MarketCard[], lt: "sale" | "rent", unit: MarketCard["price_unit"], ptype = "flat") =>
  cards.find((c) => c.listing_type === lt && c.segment === "residential" && c.ptype === ptype && c.price_unit === unit && c.area_basis === "unknown" && c.tier === "range" && c.low !== null && c.high !== null);

/** The compact market summary inside a city or area hero: the typical flat purchase and rent band with n and date; full ranges live in the blocks below. */
export default function MarketHeroCard({ market, where }: { market: MarketPage | null; where: string }) {
  const cards = market?.cards ?? [];
  const buy = pick(cards, "sale", "total"), rent = pick(cards, "rent", "per_month");
  if (!buy && !rent) return null;
  const row = (c: MarketCard) => ({ label: "Flat", low: c.low as number, high: c.high as number, n: c.n_listings, tLow: c.typical_low, tHigh: c.typical_high, wide: c.wide_spread });
  const asOf = [buy, rent].map((c) => c?.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;
  const n = (buy?.n_listings ?? 0) + (rent?.n_listings ?? 0);
  return (
    <aside className="herocard herocard-place" aria-label={`Flat prices in ${where}`}>
      <h2>Flats in {where}</h2>
      <p className="sub scope">{inr(n)} asking listings · observed {dmy(asOf)} · indicative</p>
      {buy ? (<><h3>Buy, total price</h3><BandChart compact rows={[row(buy)]} ariaLabel={`Flat purchase price in ${where}`} /></>) : null}
      {rent ? (<><h3>Rent, per month</h3><BandChart compact rows={[row(rent)]} unit="inr_month" tone="coral" ariaLabel={`Flat monthly rent in ${where}`} /></>) : null}
    </aside>
  );
}
