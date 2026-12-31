/* Asking-rate benchmarks for a city page: what sellers and agents ask per sq ft, by locality, over time, by type, for named projects, and monthly rent by
   home size. Aggregated from public listing feeds that are never named here. Asking rates, not registered prices; each panel says so and a panel
   without data is not drawn. */
import { C, Cols, HBars, Lines, Panel, RangeBars } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import type { CityMarketRates } from "@/lib/api";
import { inr } from "@/lib/format";
import { cityRates, classRates, histories, ladder, microRates, movers, projectRates, rents, typeRates } from "@/lib/market-rates";

const rs = (v: number) => `₹${inr(Math.round(v))}`;
const sgn = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%`;

export default function MarketRatesGroup({ name, data }: { name: string; data: CityMarketRates }) {
  const rows = data.rows;
  const src = `${data.source}. Rupees per sq ft unless stated. Asking rates are what sellers ask, not what buyers paid.`;
  const cls = classRates(rows), lad = ladder(rows), mv = movers(rows), hist = histories(rows), city = cityRates(rows), types = typeRates(rows), micro = microRates(rows), proj = projectRates(rows), rent = rents(rows);
  const max = lad.length ? Math.ceil(Math.max(...lad.map((l) => l.high!)) / 2000) * 2000 : 0;
  const palette = [C.teal, C.coral, C.indigo, C.amber];
  const lastCity = city[city.length - 1], firstCity = city[0];
  return (
    <Group id="market-rates" label="mr-h" eyebrow="Asking rates" title={`What sellers ask in ${name}`}>
      {city.length > 1 ? (
        <Panel id="mr-city" title={`${name}: average asking rate by quarter`} source={src}
          takeaway={<>The average ask reached <b>{rs(lastCity.avg!)}</b> per sq ft in {lastCity.period}, {sgn(((lastCity.avg! - firstCity.avg!) / firstCity.avg!) * 100)} since {firstCity.period}.</>}>
          <Cols label="Average asking rate per sq ft by quarter" color={C.teal} cols={city.map((c) => ({ label: c.period, v: c.avg! }))} />
        </Panel>
      ) : null}
      {lad.length ? (
        <Panel id="mr-ladder" title="Asking rate by locality, lowest to highest typical ask" span={2} source={src}
          takeaway={<><b>{lad[0].locality}</b> asks the most at about <b>{rs(lad[0].avg!)}</b> per sq ft; <b>{lad[lad.length - 1].locality}</b> asks the least of the {lad.length} shown at <b>{rs(lad[lad.length - 1].avg!)}</b>.</>}>
          <RangeBars label="Typical low to high asking rate per sq ft by locality, apartments" color={C.deep}
            axis={{ max, ticks: [0, 0.25, 0.5, 0.75].map((f) => ({ v: max * f, text: rs(max * f) })) }}
            rows={lad.map((l) => ({ label: l.locality, lo: l.low!, hi: l.high!, lowText: rs(l.low!), highText: rs(l.high!) }))} />
        </Panel>
      ) : null}
      {hist.length ? (
        <Panel id="mr-trend" title="Asking rate over the last quarters, leading localities" source={src}
          takeaway={<>{hist.map((h, i) => (<span key={h.locality}>{i ? "; " : ""}{h.locality} <b>{rs(h.pts[h.pts.length - 1].v)}</b> in {h.pts[h.pts.length - 1].x}</span>))}.</>}>
          <Lines label="Average asking rate per sq ft by quarter" series={hist.map((h, i) => ({ name: h.locality, color: palette[i % palette.length], pts: h.pts, fmt: (v: number) => rs(v) }))} />
        </Panel>
      ) : null}
      {mv.up.length || mv.down.length ? (
        <Panel id="mr-movers" title="Localities where asking rates moved most, quarter on quarter" source={src}
          takeaway={<>{mv.up[0] ? <><b>{mv.up[0].locality}</b> rose most ({sgn(mv.up[0].change_pct!)})</> : null}{mv.down[0] ? <>{mv.up[0] ? "; " : ""}<b>{mv.down[0].locality}</b> fell most ({sgn(mv.down[0].change_pct!)})</> : null}.</>}>
          <HBars label="Quarterly change in the average asking rate" color={C.coral}
            rows={[...mv.up, ...mv.down].map((m) => ({ label: m.locality, v: Math.abs(m.change_pct!), text: sgn(m.change_pct!), color: m.change_pct! >= 0 ? C.teal : C.coral, sub: m.period }))} />
        </Panel>
      ) : null}
      {cls.length ? (
        <Panel id="mr-classes" title="Asking rate by kind of property" span={2} source={`${data.source}. Rupees per sq ft: the middle listing and the middle half of listings (25th to 75th percentile); only classes with at least 5 listings.`}
          takeaway={<><b>{cls[0].segment}</b> asks the most at about <b>{rs(cls[0].avg!)}</b> per sq ft (middle half {rs(cls[0].low!)}–{rs(cls[0].high!)}){cls[0].n ? <> across {inr(cls[0].n)} listings</> : null}.</>}>
          <RangeBars label="Asking rate per sq ft by kind of property, middle half of listings" color={C.slate}
            axis={(() => { const m = Math.ceil(Math.max(...cls.map((x) => x.high!)) / 5000) * 5000; return { max: m, ticks: [0, 0.25, 0.5, 0.75].map((f) => ({ v: m * f, text: rs(m * f) })) }; })()}
            rows={cls.map((x) => ({ label: x.segment, lo: x.low!, hi: x.high!, lowText: rs(x.low!), highText: rs(x.high!), n: x.n ?? undefined }))} />
        </Panel>
      ) : null}
      {types.length ? (
        <Panel id="mr-types" title="Asking rate by property type and stage" source={src}
          takeaway={<>{(() => { const t = [...types].sort((a, b) => b.avg! - a.avg!)[0]; return <><b>{t.segment}</b> asks the most at <b>{rs(t.avg!)}</b> per sq ft{t.n ? <> across {inr(t.n)} listings</> : null}</>; })()}.</>}>
          <HBars label="Average asking rate per sq ft by property type and construction stage" color={C.slate}
            rows={[...types].sort((a, b) => b.avg! - a.avg!).map((t) => ({ label: t.segment, v: t.avg!, text: rs(t.avg!), sub: [t.kind === "status_rate" && t.n ? `${inr(t.n)} projects` : "", t.change_pct != null ? `${sgn(t.change_pct)} on the quarter` : ""].filter(Boolean).join(", ") || undefined }))} />
        </Panel>
      ) : null}
      {micro.length ? (
        <Panel id="mr-micro" title="Asking rate by micro-market" source={src}
          takeaway={<><b>{micro[0].locality}</b> asks <b>{rs(micro[0].avg!)}</b> per sq ft{micro[0].change_pct != null ? <> ({sgn(micro[0].change_pct)} on the quarter)</> : null}.</>}>
          <HBars label="Average asking rate per sq ft by micro-market" color={C.indigo}
            rows={micro.map((m) => ({ label: m.locality, v: m.avg!, text: rs(m.avg!), sub: m.change_pct != null ? `${sgn(m.change_pct)} on the quarter` : undefined }))} />
        </Panel>
      ) : null}
      {proj.length ? (
        <Panel id="mr-projects" title="Highest asking rates among top projects" span={2} source={src}
          takeaway={<><b>{proj[0].name}</b> ({proj[0].locality}) asks <b>{rs(proj[0].avg!)}</b> per sq ft.</>}>
          <HBars label="Asking rate per sq ft, top projects" color={C.deep}
            rows={proj.map((p) => ({ label: `${p.name}, ${p.locality}`, v: p.avg!, text: rs(p.avg!), sub: p.change_pct != null ? `${sgn(p.change_pct)} on the quarter` : undefined }))} />
        </Panel>
      ) : null}
      {rent.length ? (
        <Panel id="mr-rent" title="Typical monthly rent by home size" source={`${data.source}. Rupees per month, asked rent.`}
          takeaway={<>A 2 BHK asks about <b>{rs(rent.find((x) => /2 bhk/i.test(x.segment))?.avg ?? rent[0].avg!)}</b> a month{rent.find((x) => /2 bhk/i.test(x.segment)) ? "" : ` (${rent[0].segment})`}.</>}>
          <Cols label="Asked monthly rent by home size" color={C.amber} cols={rent.map((x) => ({ label: x.segment, v: x.avg! }))} />
        </Panel>
      ) : null}
    </Group>
  );
}
