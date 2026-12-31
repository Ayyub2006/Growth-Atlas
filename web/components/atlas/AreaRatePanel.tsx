/* One area's asking rate in context: its typical range among the city's localities, its quarterly change and its recent history. Anonymous
   aggregated asking rates (never named), not registered prices. Rendered only when the area's name matches a locality exactly or folded. */
import { C, Lines, Panel, RangeBars } from "@/components/atlas/dash/charts";
import type { CityMarketRates } from "@/lib/api";
import { inr } from "@/lib/format";
import { classRatesFor, histories, ladder } from "@/lib/market-rates";
import { matchName } from "@/lib/name-key";

const rs = (v: number) => `₹${inr(Math.round(v))}`;
const sgn = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%`;
const same = (a: string, b: string) => ["exact", "folded"].includes(matchName(a, b));

export default function AreaRatePanel({ area, city, data }: { area: string; city: string; data: CityMarketRates }) {
  const all = ladder(data.rows, 500);
  const i = all.findIndex((r) => same(area, r.locality));
  const me = i >= 0 ? all[i] : null;
  const near = me ? all.slice(Math.max(0, Math.min(i - 2, all.length - 5)), Math.max(0, Math.min(i - 2, all.length - 5)) + 5) : [];
  const max = near.length ? Math.ceil(Math.max(...near.map((r) => r.high!)) / 2000) * 2000 : 0;
  const hist = histories(data.rows, 500).find((h) => same(area, h.locality));
  const locName = [...new Set(data.rows.filter((r) => r.kind === "listing_rate").map((r) => r.locality))].find((l) => l && same(area, l));
  const kinds = locName ? classRatesFor(data.rows, locName).filter((k) => !me || k.segment !== "Apartment") : [];
  if (!me && !kinds.length) return null;
  return (
    <section style={{ padding: "48px 0 0" }}><div className="b-w">
      <Panel id="area-rate" title={`What sellers ask in ${area}`} span={3}
        source={`${data.source}. Rupees per sq ft. Asking rates are what sellers ask, not what buyers paid.`}
        takeaway={!me ? <>The middle of {kinds[0].n} {kinds[0].segment.toLowerCase()} listings in {area} asks <b>{rs(kinds[0].avg!)}</b> per sq ft.</> : <>Apartments in {area} ask <b>{rs(me.low!)}–{rs(me.high!)}</b> per sq ft (average {rs(me.avg!)}), <b>#{i + 1}</b> of {all.length} {city} localities with an asking rate{me.change_pct != null ? <>; {sgn(me.change_pct)} on the quarter</> : null}.</>}>
        {me ? <RangeBars label={`Asking rate per sq ft, ${area} and neighbours in the ranking`} color={C.deep}
          axis={{ max, ticks: [0, 0.5].map((f) => ({ v: max * f, text: rs(max * f) })) }}
          rows={near.map((r) => ({ label: r.locality, lo: r.low!, hi: r.high!, lowText: rs(r.low!), highText: rs(r.high!) }))} /> : null}
        {kinds.length ? (
          <dl className="ctx-k" aria-label={`Asking rate by kind of property in ${area}`}>
            {kinds.map((k) => (<div key={k.segment}><dt>{k.segment}, {k.n} listings</dt><dd>{rs(k.avg!)} (middle half {rs(k.low!)}–{rs(k.high!)})</dd></div>))}
          </dl>
        ) : null}
        {hist ? <Lines label={`${area} average asking rate per sq ft by quarter`} series={[{ name: area, color: C.teal, pts: hist.pts, fmt: (v: number) => rs(v) }]} /> : null}
      </Panel>
    </div></section>
  );
}
