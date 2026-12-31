/* State market overview for a state that is not Gujarat (2026-12-04): what the state's cities, taken together, say about its housing market.
   Built only from published city data (city listing summaries, RBI / NHB city indices, state context facts); nothing is a state-wide aggregate
   the API does not hold. Every block states its source and date, takes its takeaway from the numbers it draws, and is omitted when it has no
   data. Sources are never named (portalLabel) and never blended: one source drives every price comparison. */
import { C, HBars, Lines, Panel, RangeBars } from "@/components/atlas/dash/charts";
import { Group } from "@/components/atlas/dash/group";
import CityContextGroup from "@/components/atlas/CityContextGroup";
import { getAllCityAsking, getCityContext, getIndexSeries, getStateStats, type IndexNumber, type StateCities } from "@/lib/api";
import { dmy, inr, pct, rupeeShort, shortPeriod, slugify } from "@/lib/format";
import { knownCitySlugs } from "@/lib/gujarat-dataset";
import { portalLabel } from "@/lib/portal-label";
import { chooseSource, cityBands, cityDepth, cityYields, coverage, direction, indexChange, median, priceAxis, stateRows, totalRecords } from "@/lib/state-market";

const PALETTE = [C.teal, C.coral, C.indigo, C.amber, C.deep, C.slate];
const MAX_ROWS = 14;
const MAX_SERIES = 6;
const rentK = (v: number) => (v >= 1e5 ? `₹${(v / 1e5).toFixed(1)} L` : `₹${inr(v)}`);

export default async function StateMarketReport({ state, stateName, cities }: { state: string; stateName: string; cities: StateCities["cities"] }) {
  const [everyone, stats] = await Promise.all([getAllCityAsking().catch(() => null), getStateStats(state).catch(() => null)]);
  const rows = stateRows(everyone?.rows ?? [], stateName);
  const source = chooseSource(rows);
  if (!rows.length || !source) return null;

  const known = knownCitySlugs(cities.map((c) => c.city), stats?.city_totals ?? [], slugify);
  const href = (city: string) => (known.has(slugify(city)) ? `/${state}/${slugify(city)}` : undefined);
  const bands = cityBands(rows, source), depth = cityDepth(rows), yields = cityYields(rows, source);
  const records = totalRecords(depth), cov = coverage(rows, cities.map((c) => c.city));
  const medMid = median(bands.map((b) => b.mid)), medYield = median(yields.map((y) => y.yld));
  const latest = (xs: string[]) => xs.sort().pop() ?? null;
  const priceDay = dmy(latest(bands.map((b) => b.asOf))), allDay = dmy(latest(rows.map((r) => r.as_of)));
  const src = portalLabel(source);
  const rbiChg = indexChange(cities, "rbi_hpi"), nhbChg = rbiChg ? null : indexChange(cities, "nhb_residex");
  const chg = rbiChg ?? nhbChg, chgName = rbiChg ? "RBI house price index" : "NHB RESIDEX";

  // price direction and state context: per-city index series (parallel, settled) for cities with an index, plus one context read
  const indexed = [...cities].sort((a, b) => (depth.findIndex((d) => d.city === a.city) + 1 || 999) - (depth.findIndex((d) => d.city === b.city) + 1 || 999)).slice(0, 10);
  const ctxCity = depth[0]?.city ?? cities[0]?.city;
  const [seriesBy, context] = await Promise.all([
    Promise.all(indexed.map(async (c) => {
      const [r, h] = await Promise.all([getIndexSeries("rbi_hpi", "city", c.city).catch(() => null), getIndexSeries("nhb_residex", "city", c.city).catch(() => null)]);
      return { city: c.city, rbi: r?.points ?? [], nhb: h?.points ?? [] };
    })),
    ctxCity ? getCityContext(state, ctxCity).catch(() => null) : Promise.resolve(null),
  ]);
  const dir = direction(seriesBy, (p: IndexNumber) => shortPeriod(p.period, p.provisional), MAX_SERIES);
  const stateFacts = context && context.state.length ? { city: [], state: context.state } : null;

  const shown = bands.slice(0, MAX_ROWS), axis = priceAxis(Math.max(0, ...shown.map((b) => b.hi)));
  const dear = bands[0], cheap = bands[bands.length - 1], deepest = depth[0], bestY = yields[0], worstY = yields[yields.length - 1];
  const kpis = [
    { key: "cities", value: String(cov.withData.length), label: `${cov.withData.length === 1 ? "city" : "cities"} with listing data` },
    { key: "records", value: inr(records), label: "usable listing records (sale and rent)" },
    medMid != null ? { key: "ask", value: rupeeShort(medMid), label: `median flat asking, middle of ${bands.length} ${bands.length === 1 ? "city" : "cities"}` } : null,
    medYield != null ? { key: "yield", value: `${medYield.toFixed(1)}%`, label: `gross asking yield, 2 BHK apartment, middle of ${yields.length} ${yields.length === 1 ? "city" : "cities"}` } : null,
    chg ? { key: "idx", value: pct(chg.median), label: `${chgName}, over the year, middle of ${chg.cities} ${chg.cities === 1 ? "city" : "cities"}` } : null,
  ].filter((k): k is NonNullable<typeof k> => k != null);

  return (
    <>
      <section id="state-market-intro" className="dash" aria-label={`${stateName} market at a glance`} data-state-market="">
        <div className="b-w">
          <p className="dp-t">What this page shows: the {stateName} housing market as its cities show it. Asking prices and rents from public property listings, price direction from the RBI and NHB indices, and state-level public facts, each block with its source and date.</p>
          <ul className="dk-row" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))" }} aria-label={`${stateName} headline numbers`}>
            {kpis.map((k) => (<li key={k.key} className="dk"><b>{k.value}</b><span>{k.label}</span></li>))}
          </ul>
          <p className="dp-s" id="sm-coverage" data-state-coverage="">Coverage: listing data for {cov.withData.join(", ")}{cov.withoutCount > 0 ? `; ${cov.withoutCount} more ${cov.withoutCount === 1 ? "city has" : "cities have"} a price index but no listing data yet, so no listing figure is shown for ${cov.withoutCount === 1 ? "it" : "them"}` : ""}. Latest capture {allDay}.</p>
        </div>
      </section>
      <Group id="state-market" label="sm-h" eyebrow="State market overview" title={`${stateName}: what cities show`}>
        {shown.length >= 1 ? (
          <Panel id="sm-price" span={2} title="Flat asking price by city" source={`${src} apartments for sale, 10th to 90th percentile of asking prices, each city at its newest capture (latest ${priceDay}); cities with 20+ listings. Asking prices, not sale prices.`}
            takeaway={<>{dear.city} is dearest at a median <b>{rupeeShort(dear.mid)}</b>{bands.length > 1 ? <>; {cheap.city} is lowest at <b>{rupeeShort(cheap.mid)}</b></> : null}. Bars span the 10th to 90th percentile.</>}>
            <RangeBars label={`Flat asking price range by city in ${stateName}`} color={C.teal} axis={axis}
              rows={shown.map((b) => ({ label: b.city, lo: b.lo, hi: b.hi, href: href(b.city), lowText: rupeeShort(b.lo), highText: rupeeShort(b.hi), n: b.n }))} />
          </Panel>
        ) : null}
        {depth.length >= 2 ? (
          <Panel id="sm-depth" title="Listing depth by city" source={`Residential sale and rent listing records that passed the checks, all sources, each city at its newest capture (latest ${allDay}). Records, not unique homes.`}
            takeaway={<>{deepest.city} has the most records, <b>{inr(deepest.n)}</b> of {inr(records)}; a thin city&apos;s figures are less certain.</>}>
            <HBars label={`Usable listing records by city in ${stateName}`} color={C.indigo} rows={depth.slice(0, MAX_ROWS).map((d) => ({ label: d.city, v: d.n, text: inr(d.n), href: href(d.city) }))} />
          </Panel>
        ) : null}
        {yields.length >= 2 ? (
          <Panel id="sm-yield" title="Rent against price" source={`${src}, 2 BHK apartments, median asking rent x 12 over median asking price, same capture day, 20+ listings each side. A yield on asking figures, not a return.`}
            takeaway={<>{bestY.city} asks the most rent for its price, <b>{bestY.yld.toFixed(1)}%</b> a year; {worstY.city} the least, <b>{worstY.yld.toFixed(1)}%</b>.</>}>
            <HBars label={`Gross asking yield by city in ${stateName}`} color={C.coral} rows={yields.map((y) => ({ label: y.city, v: y.yld, text: `${y.yld.toFixed(1)}%`, href: href(y.city), sub: `${rentK(y.rent)}/mo rent · ${rupeeShort(y.price)} price` }))} />
          </Panel>
        ) : null}
        {dir ? (
          <Panel id="sm-direction" span={2} title="Price direction" source={`${dir.measure === "rbi_hpi" ? "RBI house price index (registered transactions)" : "NHB RESIDEX (lender valuations)"}, change over the year per quarter, cities with a published series; latest ${dir.xs[dir.xs.length - 1]}. ${dir.measure === "rbi_hpi" ? "" : "No city has enough RBI quarters here. "}Direction of prices, not a price level.`}
            takeaway={(() => { const l = dir.series.map((s) => ({ city: s.city, v: s.pts[s.pts.length - 1].v })).sort((a, b) => b.v - a.v); return <>{l[0].city} is up <b>{pct(l[0].v)}</b> over the year in the latest quarter{l.length > 1 ? <>; {l[l.length - 1].city} <b>{pct(l[l.length - 1].v)}</b></> : null}.</>; })()}>
            <Lines label={`Year-over-year index change, ${stateName} cities`} xs={dir.xs}
              series={dir.series.map((s, i) => ({ name: s.city, color: PALETTE[i % PALETTE.length], pts: s.pts, fmt: (v: number) => `${v.toFixed(1)}%` }))} />
          </Panel>
        ) : null}
      </Group>
      {stateFacts ? <CityContextGroup name={stateName} stateName={stateName} context={stateFacts} /> : null}
    </>
  );
}
