import { settle } from "@/lib/settle";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import AreaView from "@/components/tpl/AreaView";
import { areaData } from "@/lib/boards/area";
import UnitSupplyBlock from "@/components/atlas/UnitSupplyBlock";
import { unitSupplyView } from "@/lib/boards/supply";
import { getBhk, getCityMarket, getCityMarketRates, getDistricts, getIndexSeries, getPlanningNotices, getUnitSupply } from "@/lib/api";
import { AuthorityNotices, CityIndexCard, DevelopmentWindows, OlderVsNow, PriceCharts, PriceChartsMore, Signals } from "@/components/atlas/AreaBriefBlocks";
import DevelopersBlock from "@/components/atlas/DevelopersBlock";
import AreaRatePanel from "@/components/atlas/AreaRatePanel";
import AreaSupplyInsights from "@/components/atlas/AreaSupplyInsights";
import { districtReportsOn } from "@/lib/district-reports-flag";
import DistrictAreaReport from "@/components/atlas/DistrictAreaReport";
import AreaLocationCard from "@/components/atlas/AreaLocationCard";
import { siblingLinks } from "@/lib/area-siblings";
import { districtMarket } from "@/lib/district-markets";
import { slugify } from "@/lib/format";
import { districtNote } from "@/lib/area-district";
import PriceAbout from "@/components/atlas/PriceAbout";
import BhkTiles from "@/components/atlas/BhkTiles";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import { BarChart, LineChart, type ChartLabel } from "@/components/Charts";
import LazyLens from "@/components/LazyLens";
import AdSlot from "@/components/AdSlot";
import ProjectCards from "@/components/ProjectCards";
import Hero from "@/components/Hero";
import WhyStatus from "@/components/WhyStatus";
import { getCityLocalities, type LocalityPage, type SeriesPoint } from "@/lib/api";
import { count, dmy, fmtPeriod, MISSING, money, pct, yoyLabel } from "@/lib/format";
import { formatPrice, formatPriceTyped } from "@/lib/price";
import { localityFindings } from "@/lib/findings";
import { othersText, ptypeLabel, typedPrices } from "@/lib/price-types";
import { localityClaim } from "@/lib/hero";
import MarketBlocks from "@/components/atlas/MarketBlocks";
import DelhiCivicBlock from "@/components/atlas/DelhiCivicBlock";
import MarketHeroCard from "@/components/atlas/MarketHeroCard";
import { getLocalityMarket } from "@/lib/api";
import { localitiesAround, nearest } from "@/lib/geo";
import { breadcrumbLd, datasetLd, ldScript, localityRobots, placeLd, robotsMeta, type Crumb } from "@/lib/seo";
import { loadLocality, withTypedPrices } from "@/lib/site";

type Params = { state: string; city: string; locality: string };

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const p = await params;
  const loc = await loadLocality(p.state, p.city, p.locality);
  const robots = robotsMeta(localityRobots(loc.city_gate, typedPrices(loc.price, loc.price_by_type).primary ? "range" : loc.price.tier, loc.supply.projects.value)); // any typed range makes the page indexable
  return {
    // an Ahmedabad-MARKET area in another district says so (Adalaj, Bhat, Gandhinagar, Kalol: Gandhinagar district)
    title: districtNote(loc.city, loc.name) ? `${loc.name} (${districtNote(loc.city, loc.name)!.district} district), ${loc.city} market, ${loc.state}` : `${loc.name}, ${loc.city}, ${loc.state}`,
    description: `${loc.name}, ${loc.city}${districtNote(loc.city, loc.name) ? ` market (in ${districtNote(loc.city, loc.name)!.district} district)` : ""}: city price-index direction, GujRERA project counts and declared dates, with sources. Asking prices only where evidence allows a range.`,
    robots,
    alternates: { canonical: `/${p.state}/${p.city}/${p.locality}` },
  };
}

function rbiSeries(loc: LocalityPage) {
  const rbi = loc.series.filter((s) => s.measure === "rbi_hpi");
  const city = rbi.filter((s) => s.scope === "city");
  const india = new Map(rbi.filter((s) => s.scope === "india").map((s) => [s.period, s]));
  const labels: ChartLabel[] = city.map((s) => ({ period: s.period, provisional: s.provisional }));
  return { city, labels, india: city.map((s) => india.get(s.period)?.value ?? null) };
}

export default async function LocalityRoute({ params }: { params: Promise<Params> }) {
  const p = await params;
  if (p.state === "gujarat" && p.city === "ahmedabad") {
    // area page: Nash's reference board "4 · Area — Bopal", values live from the API
    const areaRates = await getCityMarketRates(p.state, p.city).catch(() => null);
    const [d, units, bhk, locBrief, distBrief] = await Promise.all([
      areaData(p.state, "Gujarat", p.city, p.locality),
      getUnitSupply("locality", `${p.city}/${p.locality}`).catch(() => null),
      getBhk("locality", `${p.state}/${p.city}/${p.locality}`).catch(() => null),
      loadLocality(p.state, p.city, p.locality).catch(() => null),
      getDistricts(p.state).catch(() => null),
    ]);
    // Bopal pilot (Nash 2026-11-27): the full decision brief. Other Ahmedabad areas keep the existing blocks until the pilot is approved.
    const pilot = p.locality === "bopal";
    const [bMarket, cMarket, rbiS, nhbS, noticesB] = pilot ? await Promise.all([
      getLocalityMarket(p.locality, p.city).catch(() => null),
      getCityMarket(p.city).catch(() => null),
      getIndexSeries("rbi_hpi", "city", d.cityName).catch(() => null),
      getIndexSeries("nhb_residex", "city", d.cityName).catch(() => null),
      getPlanningNotices(p.city).catch(() => null),
    ]) : [null, null, null, null, null];
    const bCards = bMarket?.cards ?? [];
    const older = d.older && locBrief?.price && locBrief.evidence === "range" && locBrief.price.low != null && locBrief.price.high != null ? { low: locBrief.price.low as number, high: locBrief.price.high as number } : null;
    if (!d.name || d.name === p.locality) notFound();
    const briefTotal = distBrief?.districts.find((x) => slugify(x.district) === p.city)?.projects_total ?? null;
    const uv = unitSupplyView(units, d.name, undefined, d.linkedReg);
    const crumbsA: Crumb[] = [{ name: "India", path: "/" }, { name: "Gujarat", path: `/${p.state}` }, { name: d.cityName, path: `/${p.state}/${p.city}` }, { name: d.name, path: `/${p.state}/${p.city}/${p.locality}` }];
    return (
      <>
        {[placeLd(d.name, crumbsA[3].path, "Place", crumbsA[2]), breadcrumbLd(crumbsA)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
        <AreaView d={d} rangeCards={pilot && bCards.length ? <PriceCharts cards={bCards} name={d.name} /> : undefined} moreCards={pilot && bCards.length ? <PriceChartsMore cards={bCards} name={d.name} /> : undefined} cityCard={pilot && rbiS ? <CityIndexCard city={d.cityName} area={d.name} rbi={rbiS.points} nhb={nhbS?.points ?? []} /> : undefined} olderCard={pilot ? <OlderVsNow cards={bCards} older={older} /> : undefined} heroLinks={bhk && (Object.keys(bhk.sale).length || Object.keys(bhk.rent).length) ? <a href="#bhk" aria-label="Prices by bedrooms (BHK)" style={{ display: "flex", alignItems: "center", minHeight: "44px", minWidth: "44px", padding: "0 14px", borderRadius: "12px", border: "1px solid var(--k-border-2E4663)", color: "var(--k-text-EAF0F6)", fontWeight: 700, fontSize: "14px", textDecoration: "none", whiteSpace: "nowrap" }}>BHK</a> : null} extra={<><section style={{ padding: "24px 0 0" }}><div className="b-w"><PriceAbout id="why-price" limited={false} /></div></section><AreaLocationCard area={d.name} cityName={d.cityName} cityHref={`/${p.state}/${p.city}`} siblings={d.sib.dots} index={d.sib.index} /><section style={{ padding: "48px 0 0" }}><div className="b-w"><BhkTiles data={bhk} where={d.name} /></div></section>{pilot && locBrief ? <><DevelopmentWindows loc={locBrief} rbi={rbiS?.points ?? []} /><Signals loc={locBrief} cards={bCards} cityCards={cMarket?.cards ?? []} units={uv} /></> : null}{pilot ? <DevelopersBlock district="Ahmedabad" scopeName="Bopal" areaSlug={p.locality} areaName={d.name} basePath={`/${p.state}/${p.city}`} /> : null}{locBrief && p.locality === "bopal" ? <AreaSupplyInsights /* pilot: Bopal only until Nash approves rollout (2026-11-27) */ loc={locBrief} districtTotal={briefTotal} /> : null}<UnitSupplyBlock v={uv} scopeNote={uv ? `Only projects whose GujRERA address is matched to ${d.name} are counted here.` : undefined} />{pilot ? <AuthorityNotices area={d.name} city={d.cityName} notices={noticesB?.items ?? []} /> : null}{areaRates ? <AreaRatePanel area={d.name} city={d.cityName} data={areaRates} /> : null}</>} />
      </>
    );
  }
  const loc = await loadLocality(p.state, p.city, p.locality);
  const cityList = await getCityLocalities(p.city);
  const siblings = cityList ? await withTypedPrices(p.city, cityList.localities) : [];
  const { city, labels, india } = rbiSeries(loc);
  const latest: SeriesPoint | undefined = city[city.length - 1];
  const projects = loc.supply.projects, future = loc.supply.projects_future_completion;
  const asOf = dmy(loc.rera_as_of ?? projects.as_of);
  const crumbs: Crumb[] = [
    { name: "India", path: "/" },
    { name: loc.state, path: `/${p.state}` },
    { name: loc.city, path: `/${p.state}/${p.city}` },
    { name: loc.name, path: `/${p.state}/${p.city}/${p.locality}` },
  ];
  const near = nearest(loc.city, loc.name, siblings.map((s) => s.name), 4).map((n) => siblings.find((s) => s.name === n)!);
  const around = localitiesAround(loc.city, loc.name, siblings.map((s) => s.name), 4);
  const aroundList = around.names.map((n) => siblings.find((s) => s.name === n)!);
  const options = [loc, ...near].map((s) => ({ slug: s.slug, name: s.name })).slice(0, 5);
  const market = await getLocalityMarket(p.locality, p.city);
  const tp = typedPrices(loc.price, loc.price_by_type);
  const lead = tp.primary?.price ?? loc.price; // the flat range, else the first house or plot range (type named below)
  const leadType = tp.primary?.type ?? "flat";
  const priced = tp.primary !== null;
  const hasIndex = labels.length > 1; // no city index and no area range: the empty price-only sections are not shown
  // location context (point + same-city links) wherever the city has a checked point set (Surat district market)
  const sib = siblingLinks(cityList?.localities ?? [], p.locality, `/${p.state}/${p.city}`);
  const areaCard = districtMarket(p.city) ? await settle(<AreaLocationCard area={loc.name} cityName={loc.city} cityHref={`/${p.state}/${p.city}`} siblings={sib.dots} index={sib.index} />) : null
  if (districtMarket(p.city) && districtReportsOn()) {
    // the shared page template (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md): district-market areas use the board shell, not the old layout
    const [units, bhkD, nhb, districts, ratesD] = await Promise.all([
      getUnitSupply("locality", `${p.city}/${p.locality}`).catch(() => null),
      getBhk("locality", `${p.state}/${p.city}/${p.locality}`).catch(() => null),
      getIndexSeries("nhb_residex", "city", loc.city).catch(() => null),
      getDistricts(p.state).catch(() => null),
      getCityMarketRates(p.state, p.city).catch(() => null),
    ]);
    const districtTotal = districts?.districts.find((d) => slugify(d.district) === p.city)?.projects_total ?? null;
    return (
      <DistrictAreaReport state={p.state} city={p.city} stateName={loc.state} loc={loc} cityList={cityList} districtTotal={districtTotal}
        rbi={city} nhb={nhb?.points ?? []} bhk={bhkD} units={unitSupplyView(units, loc.name)} areaCard={areaCard} rates={ratesD} />
    );
  }
  const lds = [
    placeLd(loc.name, crumbs[3].path, "Place", crumbs[2]),
    breadcrumbLd(crumbs),
    datasetLd(`RBI house price index, ${loc.city}`, crumbs[3].path, city),
  ].filter((x): x is Record<string, unknown> => x !== null);

  return (
    <>
      {lds.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <div className="grid12">
        <div style={{ order: -3 }}>
          <Breadcrumbs crumbs={crumbs} />
          <h1>{loc.name}, {loc.city}</h1>
        </div>
        <div className="g-strip order-late" style={{ order: 4 }}><AdSlot slot="strip" kind="strip" index={0} /></div>
        <div style={{ order: -1 }}>
          <Hero
            side={<MarketHeroCard market={market} where={loc.name} />}
            claim={localityClaim(loc.name, future.value, projects.value, priced)}
            actions={<nav className="jump only-narrow" data-hero="actions" aria-label="Jump to a section"><span>Jump to</span><a href="#projects">Projects</a>{hasIndex && <a href="#chart">Price direction</a>}{priced && <a href="#budget">Budget lens</a>}<a href="#supply">Supply charts</a>{areaCard && <a href="#where">Location</a>}</nav>}
            chips={[
              { v: count(future.value), k: "projects list a future declared date", s: `GujRERA, ${asOf}`, src: `GujRERA export of ${asOf}. ${count(future.value)} of the ${count(projects.value)} registered projects here list a future date; counts are projects, not units.` },
              { v: latest?.yoy_pct != null ? pct(latest.yoy_pct) : MISSING, k: `${loc.city} index, over the year`, s: latest ? `RBI, ${fmtPeriod(latest.period, latest.provisional)}` : "No city index yet", src: latest ? `RBI house price index, ${fmtPeriod(latest.period, latest.provisional)}${yoyLabel(latest) ? `, ${yoyLabel(latest)}` : ""}. ${loc.name} trend: tracking.` : "No city index yet." },
            ]}
            caveat={<>Counts are projects whose GujRERA address names {loc.name} and no other locality.</>}
            price={{ k: leadType === "flat" ? "Asking price, ₹/sqft" : `${ptypeLabel(leadType)} asking price, ₹/sqft`, v: formatPrice(lead), n: (<>{priced ? `Possible ${leadType === "flat" ? "" : `${leadType} `}asking-price range per sqft${lead.area_basis && lead.area_basis !== "unknown" ? `, ${lead.area_basis.replace(/_/g, " ")} area` : ""}${lead.indicative ? ", indicative" : ""}${lead.as_of ? `, as of ${dmy(lead.as_of)}` : ""}.` : "No price range for this area yet."}<WhyStatus id="why-price" price={lead} extra={tp.others.length > 0 ? <p className="sub" style={{ margin: "4px 0 0" }}>Also: {othersText(tp.others)}.</p> : undefined} /></>) }}
          />
        </div>
        <div className="span-12" style={{ order: -1 }}><MarketBlocks market={market} where={loc.name} /></div>
        {p.state === "delhi" && p.city === "delhi" ? <div className="span-12">{await settle(<DelhiCivicBlock state={p.state} city={p.city} areaName={loc.name} />)}</div> : null}
        {areaCard && <div className="span-12" style={{ order: 0 }}>{areaCard}</div>}
        {hasIndex && <div className="span-8 card" id="chart" style={{ order: 0 }}>
          <h2>Price direction</h2>
          <p className="sub">RBI index for {loc.city} and all India (registered transactions, base 2022-23 = 100). {loc.name} has no line here: {priced ? "its asking price is a range with no history yet" : "no asking range is published for it yet"}, and a different measure is never drawn on this scale.</p>
          {labels.length > 1 ? (
            <LineChart
              id="ch1"
              labels={labels}
              yLabel="Registered-transaction index, base 2022-23 = 100"
              source="Source: RBI DBIE House Price Index."
              series={[{ name: `${loc.city}, RBI`, cls: "ln", values: city.map((s) => s.value) }, { name: "All India, RBI", cls: "ln2", values: india }]}
            />
          ) : <div className="empty">No index history for this city yet.</div>}
        </div>}
        <div className="span-4 order-late" style={{ order: 1 }}><AdSlot slot="feature" kind="feature" index={1} /></div>
        {priced && <div className="span-12 card" id="budget" style={{ order: 2 }}>
          <LazyLens city={p.city} options={options} initial={options.slice(0, 2).map((o) => o.slug)} initialType={leadType} rich={(market?.cards ?? []).some((c) => c.price_unit === "per_sqft" && c.listing_type === "sale" && c.typical_low != null && c.area_basis !== "unknown")} />
        </div>}
        <div className="span-6 order-late" style={{ order: 3 }}><AdSlot slot="band" kind="band" index={2} /></div>
        <div className="span-6 card" style={{ order: 3 }}>
          <h2>What the data says</h2>
          <ul className="plain">
            {localityFindings({ name: loc.name, price: lead, priceType: leadType, priceAsOf: lead.as_of ?? loc.price_as_of, projects, future, startYears: loc.supply_by_start_year, completionYears: loc.supply_by_completion_year }).map((t) => <li key={t}>{t}</li>)}
          </ul>
        </div>
        <div className="span-6 card" id="supply" style={{ order: 5 }}>
          <h2>Projects by start year</h2>
          <p className="sub">GujRERA address names {loc.name} only. Count of projects, not units. Source: GujRERA registered start date.</p>
          <BarChart id="ch2" data={loc.supply_by_start_year} yLabel="Projects registered, by declared start year" unit="projects" />
        </div>
        <div className="span-6 card" style={{ order: 5 }}>
          <h2>Declared completion year</h2>
          <p className="sub">Types: {loc.types.length ? loc.types.map((t) => `${t.key} ${t.projects}`).join(", ") : "not known"}.</p>
          <BarChart id="ch3" data={loc.supply_by_completion_year} yLabel="Projects, by declared completion year" unit="projects" />
        </div>
        <div className="span-6 card" style={{ order: 6 }}>
          <h3>{around.nearby ? "Nearby localities" : `More localities in ${loc.city}`}</h3>
          <ul className="plain nolist">
            {aroundList.map((s) => (
              <li key={s.slug}><Link href={s.url}><strong>{s.name}</strong></Link><br /><span className="sub">{formatPriceTyped(s.price)}</span></li>
            ))}
          </ul>
        </div>
        <div className="span-3 order-late" style={{ order: 6 }}><AdSlot slot="card1" kind="card" index={3} /></div>
        <div className="span-3 order-late" style={{ order: 6 }}><AdSlot slot="card2" kind="card" index={4} /></div>
        <div className="span-12 card o-proj" id="projects">
          <h2>New and recent projects</h2>
          <p className="sub">Projects whose GujRERA address names {loc.name}, newest start first. Prices are promoter-declared unit-price bounds in the register (verify there), not asking prices.</p>
          {loc.new_projects.length === 0 ? <div className="empty">No projects are matched to this locality in the export.</div> : (
            <>
              <div className="tablewrap ptable" tabIndex={0} role="region" aria-label="Project details (scrolls sideways on a small screen)">
                <table>
                  <thead><tr><th>Project</th><th>Type</th><th className="num">Declared unit-price bounds</th><th>Start</th><th>Completion</th></tr></thead>
                  <tbody>
                    {loc.new_projects.map((q) => (
                      <tr key={q.entity_id}>
                        <th scope="row"><Link href={`/projects/${q.entity_id}`}>{q.name}</Link></th>
                        <td>{q.ptype ?? "not stated"}</td>
                        <td className="num">{declared(q.declared_unit_price)}</td>
                        <td>{dmy(q.start_date)}</td><td>{dmy(q.completion_date)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ProjectCards
                total={projects.value}
                projects={loc.new_projects.map((q) => ({ id: q.entity_id, name: q.name, ptype: q.ptype, start: q.start_date, done: q.completion_date, declared: { min: q.declared_unit_price.declared_unit_price_min, max: q.declared_unit_price.declared_unit_price_max, swapped: q.declared_unit_price.bounds_swapped } }))}
              />
            </>
          )}
        </div>
      </div>
    </>
  );
}

function declared(d: LocalityPage["new_projects"][number]["declared_unit_price"]): string {
  if (d.declared_unit_price_min === null || d.declared_unit_price_max === null) return "not stated";
  return `${money(d.declared_unit_price_min)} to ${money(d.declared_unit_price_max)}${d.bounds_swapped ? " (reordered)" : ""}`;
}
