import BandChart from "@/components/atlas/BandChart";
import type { Band } from "@/components/atlas/BandChart";
import { dmy, inr } from "@/lib/format";

/** State hero: the most-listed cities' typical flat purchase and rent bands, with n and date. There is no single state-wide price. */
export default function StateHeroCard({ state, buy, rent, asOf }: { state: string; buy: Band[]; rent: Band[]; asOf: string | null }) {
  const top = (rows: Band[]) => [...rows].sort((a, b) => (b.n ?? 0) - (a.n ?? 0)).slice(0, 3);
  const b = top(buy), r = top(rent);
  if (!b.length && !r.length) return null;
  const n = [...buy, ...rent].reduce((a, x) => a + (x.n ?? 0), 0);
  return (
    <aside className="herocard herocard-place" aria-label={`Flat prices in ${state}'s largest markets`}>
      <h2>Flats in {state}&apos;s largest markets</h2>
      <p className="sub scope">{inr(n)} asking listings · observed {dmy(asOf)} · indicative · no single state-wide price</p>
      {b.length ? (<><h3>Buy, total price</h3><BandChart compact rows={b} ariaLabel={`Flat purchase price by city in ${state}`} /></>) : null}
      {r.length ? (<><h3>Rent, per month</h3><BandChart compact rows={r} unit="inr_month" tone="coral" ariaLabel={`Flat monthly rent by city in ${state}`} /></>) : null}
    </aside>
  );
}
