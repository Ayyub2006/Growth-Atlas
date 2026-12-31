import type { Metadata } from "next";
import StateBoard from "@/components/tpl/boards/State";
import { stateData } from "@/lib/boards/state";
import UnitSupplyBlock from "@/components/atlas/UnitSupplyBlock";
import PriceAbout from "@/components/atlas/PriceAbout";
import GujaratBuyerCosts from "@/components/atlas/GujaratBuyerCosts";
import { settle } from "@/lib/settle";
import GujaratListingsLink from "@/components/atlas/GujaratListingsLink";
import StateCityMap from "@/components/atlas/StateCityMap";
import StateMarketReport from "@/components/atlas/StateMarketReport";
import { latestPeriod } from "@/lib/period-key";
import PolygonChoropleth from "@/components/atlas/PolygonChoropleth";
import { districtRows, footprintFills, gujaratDistrictInputs, PROJECT_BINS } from "@/lib/boards/gujarat-map";
import { GJ_DISTRICT_DISCLOSURE } from "@/lib/district-codes";
import { heatPoints } from "@/lib/boards/heat";
import { heatItem, heatUniverse } from "@/lib/boards/heat-data";
import { CITY_PAGES_WITHOUT_POINT, OSM_CITY_POINTS } from "@/lib/coords-osm";
import { unitSupplyView } from "@/lib/boards/supply";
import { getDistricts, getGujaratDataset, getStateCities, getStateStats, getUnitSupply } from "@/lib/api";
import HeatDotMap from "@/components/atlas/HeatDotMap";
import { GUJ_API, GUJ_PATH, knownCitySlugs, partialPreviewText, portalCityItems } from "@/lib/gujarat-dataset";
import { readFile } from "fs/promises";
import path from "path";
import Breadcrumbs from "@/components/Breadcrumbs";
import MapPreview from "@/components/MapPreview";
import GujaratExplorer from "@/components/GujaratExplorer";
import GujaratPipeline, { NO_RECORDS } from "@/components/GujaratPipeline";
import Hero from "@/components/Hero";
import StateHeroCard from "@/components/atlas/StateHeroCard";
import WhyStatus from "@/components/WhyStatus";
import { dmy, fmtPeriod, inr, MISSING, pct, rupeeShort } from "@/lib/format";
import { cityCoords } from "@/lib/geo";
import { stateClaim, stateIndexClaim } from "@/lib/hero";
import { boundaryPreview } from "@/lib/preview";
import { GEO_SHIPPED } from "@/lib/geo-shipped";
import { breadcrumbLd, ldScript, placeLd, placeRobots, robotsMeta } from "@/lib/seo";
import { DEEP_STATES, knownState, loadState, loadStateOrNull, titleCase } from "@/lib/site";
import { notFound } from "next/navigation";
import BlockCard from "@/components/atlas/BlockCard";
import Kpi from "@/components/atlas/Kpi";
import { getCoverage, getMarketCities } from "@/lib/api";
import BandChart, { type Band } from "@/components/atlas/BandChart";
import Link from "next/link";
import { slugify } from "@/lib/format";

type Params = { state: string };

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { state } = await params;
  const data = await loadStateOrNull(state);
  const known = knownState(state);
  if (!data && known) {
    return { title: `${known}: coverage`, description: `${known}: what Growth Atlas covers so far. No price data for this state yet; it opens as local data arrives.`, alternates: { canonical: `/${state}` }, robots: robotsMeta(placeRobots(false)) };
  }
  if (!data) notFound();
  return {
    title: data.cities.state,
    description: DEEP_STATES.includes(state)
      ? `${data.cities.state}: city price indices and GujRERA project counts by district, with the source and as-of date beside every number.`
      : `${data.cities.state}: price direction for its cities, from the registered-transaction and lender-valuation indices.`,
    alternates: { canonical: `/${state}` },
    robots: robotsMeta(placeRobots(data.cities.cities.length > 0)),
  };
}

async function geoDistricts(): Promise<string[]> {
  if (!GEO_SHIPPED) return []; // withheld (lib/geo-shipped.ts)
  const raw = await readFile(path.join(process.cwd(), "public/geo/districts.json"), "utf8");
  return (JSON.parse(raw).features as { properties: { district?: string } }[]).map((f) => f.properties.district).filter((d): d is string => !!d).sort();
}

export default async function StatePage({ params }: { params: Promise<Params> }) {
  const { state } = await params;
  if (state === "gujarat") {
    // deep-data state: Nash's reference board "2 · State — Gujarat", values live from the API
    const [d, units] = await Promise.all([stateData(state, "Gujarat"), getUnitSupply("district", "ahmedabad").catch(() => null)]);
    const uv = unitSupplyView(units, "Ahmedabad district");
    // two scopes, labelled together: the completion chart is the FULL register; unit-level detail is the Ahmedabad export
    const cov = units?.coverage && "registry_projects" in units.coverage ? units.coverage : null;
    // yrSpan is bound once (the completion chart's note); asOfProj feeds three source lines and stays a plain date
    const yrSpan = cov ? <>{d.yrSpan}, full GujRERA register (<a href="#units">unit-level detail: Ahmedabad district only, {inr(cov.projects_with_units)} of {inr(cov.registry_projects)} projects →</a>)</> : d.yrSpan;
    const tabsExtra = uv ? <a href="#units" style={{ padding: "14px 16px", fontSize: "14px", fontWeight: 600, color: "var(--k-text-C9D4E0)", textDecoration: "none" }}>Unit filings</a> : null;
    const cityItems = heatUniverse([...Object.keys(OSM_CITY_POINTS), ...CITY_PAGES_WITHOUT_POINT], ((cards) => (n: string) => cards.find((c) => c.city === n && c.state === "Gujarat"))((await getMarketCities("sale", "residential", "flat"))?.cities ?? []), (n) => `/gujarat/${slugify(n)}`);
    const sheat = heatPoints(cityItems, OSM_CITY_POINTS);
    const gjd = await getDistricts("gujarat");
    const dAsOf = dmy(gjd?.export_coverage?.as_of ?? null);
    const { ds: gjDs, countsOk } = gujaratDistrictInputs(gjd?.districts);
    const dRowsMap = districtRows(gjDs, dAsOf);
    // city dots on top of the district fills: a neutral accent (the fill scale is the district metric), each links to its city
    const cityDots = sheat.points.map((p) => ({ ...p, accent: true, r: 5 }));
    // Source flat asking prices by city (a SEPARATE measure from the GujRERA map above and the locality ranges): one comparable slice, points only.
    const portalMap = await (async () => {
      const [ds, sc, ss] = await Promise.all([getGujaratDataset().catch(() => null), getStateCities("gujarat").catch(() => null), getStateStats("gujarat").catch(() => null)]);
      if (!ds || ds.rows.length === 0) return null;
      const known = knownCitySlugs((sc?.cities ?? []).map((c) => c.city), ss?.city_totals ?? [], slugify);
      const { asOf, items } = portalCityItems(ds.rows, "MagicBricks", known, slugify, rupeeShort);
      if (!asOf || items.length === 0) return null;
      const coords: Record<string, [number, number]> = {};
      for (const it of items) { const k = Object.keys(OSM_CITY_POINTS).find((n) => n.toLowerCase() === it.name.toLowerCase()); if (k) coords[it.name] = OSM_CITY_POINTS[k]; }
      const hp = heatPoints(items, coords);
      const ranked = [...items].sort((a, b) => b.value - a.value);
      const total = items.reduce((a, i) => a + i.n, 0);
      return (
        <section id="portal-prices" style={{ padding: "0 0 40px" }} data-portal-prices="">
          <div className="b-w" style={{ display: "flex", flexWrap: "wrap", gap: "20px" }}>
            {await settle(<HeatDotMap title="Source flat asking prices by city"
              sub={`Source A flats for sale, listings captured ${dmy(asOf)}: ${inr(total)} records in ${items.length} cities. Source asking prices, separate from the locality ranges and from the registered-project map above. District outlines are geographic context only, never city price boundaries. Tap a dot or a row to open the city.`}
              label="Gujarat cities by median source asking price for flats" center={[71.7, 22.6]} zoom={6.2}
              points={hp.points} unplaced={hp.unplaced} backdrop={{ file: "gujarat-districts.json", key: "district", label: "District outlines: geographic context only, not city price boundaries" }}
              context={{ polygons: { url: "/geo/gujarat-districts.json", kind: "districts", context: true, credit: "Districts: Survey of India, via NWDP (2025)" }, note: "District outlines are geographic context only, never city price boundaries. They stay drawn if the street map cannot load." }}
              legendText={`Colour: median asking price of Source A flats for sale on ${dmy(asOf)}, in steps relative to these ${items.length} cities (not a market value). Lower`}
              emptyValueText="No usable source flat-sale record in this capture" sizeText="Bigger dot = more Source A records (a sample size, not demand)" swipeText="Swipe table sideways for source, date and sample size →" valueHeading="Median asking (10th–90th)" basisHeading="Source, capture date" listLabel="Open the ranked city table" openList
              rows={ranked.map((i) => ({ name: i.name, href: i.href, value: i.valueText, n: i.n, basis: i.basis, asOf: i.asOf }))}
              source={`Source A listings via the Growth Atlas portal-listing dataset; asking prices, not sale prices; one source and one capture date; dot size = records, a city with fewer than 30 is marked "few listings" but still shown`} />)}
            {(() => { const note = partialPreviewText(ds.complete, ds.rows.length, ds.total); return note ? (
              <p className="b-src" data-partial-preview="" style={{ flexBasis: "100%", margin: 0 }}>
                {note} {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- JSON endpoint, not a page */}
                <a href={GUJ_API}>Open the dataset JSON</a> or <a href={GUJ_PATH}>the dataset page</a> for every row.
              </p>) : null; })()}
          </div>
        </section>
      );
    })();
    const mapCard = await settle(
      <PolygonChoropleth dataAttr="gujarat-map" frameClass="mapframe-state" title="GujRERA registered projects by district"
        sub={`${GJ_DISTRICT_DISCLOSURE} Dots are cities: tap one to open it. Districts are not city pages.`}
        label="Gujarat districts by GujRERA registered projects" url="/geo/gujarat-districts.json" kind="districts"
        bbox={[[68.1, 20.1], [74.5, 24.75]]} center={[71.7, 22.6]} zoom={6.2} bins={PROJECT_BINS}
        rows={dRowsMap} fills={footprintFills(gjDs, dAsOf)} points={cityDots} listHref="#cities"
        columns={["District", "Registered projects"]} credit="Districts: Survey of India, via NWDP (2025)"
        note={`${countsOk ? `Registered projects from the GujRERA register export of ${dAsOf}.` : "District project counts are unavailable right now: every district is shown neutral; boundaries and city links still work."} ${GJ_DISTRICT_DISCLOSURE} City positions: OpenStreetMap place points.`} />
    );
    const extra = <><section style={{ padding: "24px 0 0" }}><div className="b-w"><PriceAbout id="why-price" /></div></section><section style={{ padding: "24px 0 0" }}><div className="b-w"><GujaratBuyerCosts /></div></section><UnitSupplyBlock v={uv} scopeNote={uv ? "Ahmedabad district only: it is the one district with unit filings in Atlas so far, so these are not Gujarat-wide figures." : undefined} /></>;
    const crumbsG = [{ name: "India", path: "/" }, { name: "Gujarat", path: `/${state}` }];
    return (
      <>
        {[placeLd("Gujarat", `/${state}`, "State", crumbsG[0]), breadcrumbLd(crumbsG)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
        <div className="tpl-board tpl-state"><StateBoard v={{ ...d, extra, tabsExtra: <>{tabsExtra}{portalMap ? <a href="#portal-prices" data-portal-tab="" style={{ padding: "14px 16px", fontSize: "14px", fontWeight: 600, color: "var(--k-text-C9D4E0)", textDecoration: "none" }}>Asking-price map</a> : null}</>, yrSpan, mapCard, heroNote: await settle(<GujaratListingsLink compact />), portalMap }} /></div>
      </>
    );
  }
  const loaded = await loadStateOrNull(state);
  const known = knownState(state);
  if (!loaded) {
    if (!known) notFound();
    const cov = await getCoverage();
    const open = (cov?.states ?? []).filter((x) => x.measured || x.deep_data).map((x) => x.state);
    const crumbsN = [{ name: "India", path: "/" }, { name: known as string, path: `/${state}` }];
    return (
      <>
        <Breadcrumbs crumbs={crumbsN} />
        <h1>{known}</h1>
        <div className="kpis">
          <Kpi tone="slate" value="No data yet" label={`for ${known}`} sub="This page stays out of search results until there is local data" />
        </div>
        <BlockCard id="coverage" tone="slate" title={`What we cover in ${known}`} takeaway="Growth Atlas shows only what its sources support. For this state there is no registered-transaction index, no lender-valuation index and no verified listing evidence yet, so no figure is shown.">
          <p>Coverage grows state by state: first Gujarat (areas, listings, projects), then the states with city indices. Where a state has data, this page lists its cities and links to each.</p>
          <p>States with data today:</p>
          <ul className="plain browse">{open.map((n, i) => <li key={n}><Link href={`/${slugify(n)}`}>{n}</Link></li>)}</ul>
          <p className="sub"><Link href="/">Back to the India overview</Link> · <Link href="/how-we-calculate">How we calculate</Link></p>
        </BlockCard>
      </>
    );
  }
  const { cities, districts } = loaded;
  if (!DEEP_STATES.includes(state)) {
    // A state with city price indices only: its OWN cities, never Gujarat's districts or Ahmedabad's figures.
    // RBI and NHB are different datasets with different periods: rows are alphabetical (never a mixed cross-source ranking) and each says its own measure and period.
    const idxOf = (c: (typeof cities.cities)[number]) => c.indices.find((i) => i.measure === "rbi_hpi") ?? c.indices.find((i) => i.measure === "nhb_residex");
    const list = [...cities.cities].sort((a, b) => a.city.localeCompare(b.city));
    const withRbi = list.filter((c) => c.indices.some((i) => i.measure === "rbi_hpi"));
    const rbiPeriod = withRbi[0]?.indices.find((i) => i.measure === "rbi_hpi");
    const crumbs2 = [{ name: "India", path: "/" }, { name: cities.state, path: `/${state}` }];
    const lds2 = [placeLd(cities.state, `/${state}`, "State", crumbs2[0]), breadcrumbLd(crumbs2)];
    return (
      <>
        {lds2.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
        <Breadcrumbs crumbs={crumbs2} />
        <h1>{cities.state}</h1>
        <Hero
          claim={stateIndexClaim(cities.state, list.length)}
          chips={[
            { v: String(list.length), k: list.length === 1 ? "city with a price index" : "cities with a price index", s: "RBI and NHB", src: "RBI house price index and NHB RESIDEX, by city." },
            { v: String(withRbi.length), k: withRbi.length === 1 ? "city with an RBI index" : "cities with an RBI index", s: rbiPeriod ? `RBI, ${fmtPeriod(rbiPeriod.period, rbiPeriod.provisional)}` : "The others have the NHB index", src: "RBI house price index (registered transactions). Cities without it have the NHB RESIDEX lender-valuation index." },
          ]}
        />
        {await settle(<StateMarketReport state={state} stateName={cities.state} cities={cities.cities} />)}
        <section className="card" id="city-reports" aria-label={`City reports in ${cities.state}`}>
          <h2>{list.length === 1 ? "City report" : "City reports"}</h2>
          <p className="sub">The full page for {list.length === 1 ? "the city" : "each city"}: price ladder, areas, rent and yield, builders, and the government and market context, each with its source.</p>
          <ul className="plain">
            {list.map((c) => (<li key={c.city}><Link href={`/${state}/${slugify(c.city)}`}><strong>Open the {c.city} report →</strong></Link></li>))}
          </ul>
        </section>
        {await settle(<StateCityMap state={cities.state} cities={list.map((c) => c.city)} heat={((rows) => {
          // ONE series, ONE quarter (never RBI and NHB on one legend): NHB RESIDEX year-over-year change at the latest
          // quarter every coloured city shares; a city without that quarter stays neutral.
          const latest = latestPeriod(rows.map((r) => r.nhb.period)); // by time, never alphabetically
          const at = rows.filter((r) => r.nhb.period === latest && r.nhb.yoy_pct != null);
          return latest && at.length ? { period: fmtPeriod(latest, at[0].nhb.provisional), values: Object.fromEntries(at.map((r) => [r.city, r.nhb.yoy_pct as number])) } : null;
        })(list.flatMap((c) => { const nhb = c.indices.find((i) => i.measure === "nhb_residex"); return nhb ? [{ city: c.city, nhb }] : []; }))} />)}
        <div className="card" id="cities">
          <h2>Cities in {cities.state}</h2>
          <ul className="plain" aria-label="Cities and their latest index change over the year">
            {list.map((c) => {
              const ix = idxOf(c);
              return (
                <li key={c.city}>
                  <Link href={`/${state}/${slugify(c.city)}`}><strong>{c.city}</strong></Link>{" "}
                  <span className="sub">{ix?.yoy_pct != null ? `${pct(ix.yoy_pct)} over the year (${ix.measure === "rbi_hpi" ? "RBI" : "NHB RESIDEX"}, ${fmtPeriod(ix.period, ix.provisional)})` : "price index loaded"}</span>
                </li>
              );
            })}
          </ul>
        </div>
      </>
    );
  }
  const geo = await geoDistricts();
  const rows = (districts?.districts ?? []).filter((d) => d.projects_total !== null).map((d) => ({ name: geo.find((g) => slugify(g) === slugify(d.district)) ?? d.district, total: d.projects_total, future: d.projects_future_completion }));
  const have = new Set(rows.map((r) => slugify(r.name)));
  const absent = geo.filter((g) => !have.has(slugify(g)));
  const nhbCities = cities.cities.map((c) => ({ c, nhb: c.indices.find((i) => i.measure === "nhb_residex") })).filter((x) => x.nhb);
  const ahd = cities.cities.find((c) => c.city === "Ahmedabad");
  const ahdNhb = ahd?.indices.find((i) => i.measure === "nhb_residex");
  const total = rows.reduce((a, d) => a + (d.future ?? 0), 0);
  const top = [...rows].sort((a, b) => (b.future ?? 0) - (a.future ?? 0))[0];
  const cov = districts?.export_coverage;
  const crumbs = [{ name: "India", path: "/" }, { name: cities.state, path: `/${state}` }];
  const lds = [placeLd(cities.state, `/${state}`, "State", crumbs[0]), breadcrumbLd(crumbs)];

  const [saleM, rentM] = await Promise.all([getMarketCities("sale"), getMarketCities("rent")]);
  const stateBands = (m: Awaited<ReturnType<typeof getMarketCities>>): Band[] =>
    (m?.cities ?? []).filter((c) => c.state === cities.state && c.low !== null && c.high !== null)
      .map((c) => ({ label: c.city, low: c.low as number, high: c.high as number, n: c.n_listings, tLow: c.typical_low, tHigh: c.typical_high, wide: c.wide_spread, href: `/${state}/${slugify(c.city)}` }));
  const buyBands = stateBands(saleM), rentBands = stateBands(rentM);
  const dateOf = (m: Awaited<ReturnType<typeof getMarketCities>>) => (m?.cities ?? []).map((c) => c.price_as_of).filter((d): d is string => !!d).sort().pop() ?? null;
  return (
    <>
      {lds.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <Breadcrumbs crumbs={crumbs} />
      <h1>{titleCase(state)}</h1>
      <Hero
        side={buyBands.length || rentBands.length ? <StateHeroCard state={cities.state} buy={buyBands} rent={rentBands} asOf={[dateOf(saleM), dateOf(rentM)].filter((d): d is string => !!d).sort().pop() ?? null} /> : undefined}
        claim={stateClaim(cities.state, top ? { name: top.name, n: top.future ?? 0 } : null)}
        actions={<nav className="jump only-narrow" data-hero="actions" aria-label="Jump to a section"><a href="#explore">Districts and map</a></nav>}
        chips={[
          { v: rows.length ? inr(total) : MISSING, k: "projects list a future declared date", s: `GujRERA, ${dmy(cov?.as_of ?? null)}`, src: `GujRERA export of ${dmy(cov?.as_of ?? null)}; a count of projects, not units.` },
          { v: ahdNhb?.yoy_pct != null ? pct(ahdNhb.yoy_pct) : MISSING, k: "Ahmedabad, over the year", s: ahdNhb ? `NHB RESIDEX, ${fmtPeriod(ahdNhb.period, ahdNhb.provisional)}` : "NHB RESIDEX", src: `NHB RESIDEX, lender valuations${ahdNhb ? `, ${fmtPeriod(ahdNhb.period, ahdNhb.provisional)}` : ""}, derived from index values.` },
        ]}
        caveat={<>{cov ? `Counted from the GujRERA export of ${dmy(cov.as_of)}: ${inr(cov.rows)} rows${cov.site_reported ? ` of ${inr(cov.site_reported)} the register site reports` : ""}. ` : ""}Districts missing from the export show {NO_RECORDS}, never zero.</>}
        price={{ k: "Price level (₹ per sqft)", v: MISSING, n: (<>No price range at this level yet.<WhyStatus id="why-price" price={ahd?.price ?? { tier: "coming_soon", status_reasons: ["no_independent_asking_price"], ptype: null, area_basis: null, date_basis: null }} /></>) }}
      />
      {buyBands.length > 0 || rentBands.length > 0 ? (
        <div className="grid2">
          {buyBands.length > 0 ? <BlockCard id="buy" tone="teal" title={`Buy: flat prices by city in ${cities.state}`} takeaway="Typical asking price (thick bar) and the full range seen (thin line). Click a city for its areas." basis={`Based on ${inr(buyBands.reduce((a, r) => a + (r.n ?? 0), 0))} flat asking listings, observed ${dmy(dateOf(saleM))}. Indicative ranges.`}><BandChart rows={buyBands} ariaLabel="Flat purchase price bands by city" /></BlockCard> : null}
          {rentBands.length > 0 ? <BlockCard id="rent" tone="coral" title={`Rent: flat rents by city in ${cities.state}`} takeaway="Monthly asking rent for flats, beside the purchase ranges." basis={`Based on ${inr(rentBands.reduce((a, r) => a + (r.n ?? 0), 0))} flat asking listings, observed ${dmy(dateOf(rentM))}. Indicative ranges.`}><BandChart rows={rentBands} unit="inr_month" tone="coral" ariaLabel="Flat monthly rent bands by city" /></BlockCard> : null}
        </div>
      ) : null}
      <div id="explore"><GujaratExplorer
        previewNode={<MapPreview preview={await boundaryPreview({ file: "districts.json", key: "district", bbox: [68.1, 20.1, 74.5, 24.75] })} />}
        initialSide={<GujaratPipeline districts={rows} absent={absent} hasDistrictData={rows.length > 0} />}
        districts={rows}
        absent={absent}
        hasDistrictData={rows.length > 0}
        cities={nhbCities.map(({ c, nhb }) => { const at = cityCoords(c.city); return { name: c.city, lng: at?.[0] ?? null, lat: at?.[1] ?? null, yoy: nhb!.yoy_pct, period: fmtPeriod(nhb!.period, nhb!.provisional) }; })}
      /></div>
    </>
  );
}
