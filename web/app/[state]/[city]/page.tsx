import { slugify } from "@/lib/format";
import type { Metadata } from "next";
import { districtReportsOn } from "@/lib/district-reports-flag";
import DistrictCityReport from "@/components/atlas/DistrictCityReport";
import CityBoard from "@/components/tpl/boards/City";
import GiftCityRoute from "@/components/atlas/GiftCityRoute";
import { cityData } from "@/lib/boards/city";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import MapPreview from "@/components/MapPreview";
import { localityDots } from "@/lib/boards/locality-dots";
import LocalityExplorer from "@/components/LocalityExplorer";
import Hero from "@/components/Hero";
import WhyStatus from "@/components/WhyStatus";
import { getAreaCities, getStateCities } from "@/lib/api";
import { count, dmy, fmtPeriod, inr, MISSING, pct, yoyLabel } from "@/lib/format";
import { formatPriceTyped, hasPrice } from "@/lib/price";
import { cityClaim, cityIndexClaim } from "@/lib/hero";
import { boundaryPreview, bboxOfOne } from "@/lib/preview";
import { breadcrumbLd, datasetLd, ldScript, placeLd, placeRobots, robotsMeta } from "@/lib/seo";
import { cityIsIndexable } from "@/lib/sitemaps";
import { cityDistrict, loadCity, withTypedPrices } from "@/lib/site";
import MarketBlocks from "@/components/atlas/MarketBlocks";
import MarketHeroCard from "@/components/atlas/MarketHeroCard";
import { settle } from "@/lib/settle";
import { getJantri, getStateStats, getGujraPipeline, getGujaratCityRows, getAreaGrowth, getProjectProfile, getAreaPsf, getAllCityAsking, getBhk, getDistrictSupply, getDistricts, getIndexSeries, getCityLocalities, getCityMarket, getCityAsking, getCityListingDetail, getCityContext, getCityMarketRates, getMarketCities, getPlanningNotices, getUnitSupply, getGujaratGlance } from "@/lib/api";
import UnitSupplyBlock from "@/components/atlas/UnitSupplyBlock";
import DevelopersBlock from "@/components/atlas/DevelopersBlock";
import MarketRatesGroup from "@/components/atlas/MarketRatesGroup";
import CityContextGroup from "@/components/atlas/CityContextGroup";
import DelhiCivicBlock from "@/components/atlas/DelhiCivicBlock";
import CityDashboard from "@/components/atlas/CityDashboard";
import PriceAbout from "@/components/atlas/PriceAbout";
import GujaratListingsLink, { GujaratListingsLinkView } from "@/components/atlas/GujaratListingsLink";
import CityPortalCompare from "@/components/atlas/CityPortalCompare";
import CityProjectPipeline from "@/components/atlas/CityProjectPipeline";
import { pipelineFor } from "@/lib/gujrera-pipeline";
import CityAskingPrices from "@/components/atlas/CityAskingPrices";
import { askingBlocks, askingDescription } from "@/lib/city-asking";
import { sourceCompare } from "@/lib/gujarat-dataset";
import GrowingAreas from "@/components/atlas/GrowingAreas";
import { toClientRows, type GrowthRow } from "@/lib/growth-rows";
import { districtNote } from "@/lib/area-district";
import { districtOfCity, districtSlug } from "@/lib/city-district";
import CityLevelReport from "@/components/atlas/CityLevelReport";
import CityIndexOnly from "@/components/atlas/CityIndexOnly";
import DataCoverage, { type MissingBlock } from "@/components/atlas/DataCoverage";
import promoters from "@/data/promoters.json";
import AreasTable, { type AreaRow } from "@/components/atlas/AreasTable";
import AreaSupplyInsights from "@/components/atlas/AreaSupplyInsights";
import { CityIndexCard, DevelopmentWindows, PriceChartsColumns, Signals } from "@/components/atlas/AreaBriefBlocks";
import { priceTile } from "@/lib/boards/tiles";
import type { LocalityPage, MarketCard } from "@/lib/api";
import PriceTypeTiles from "@/components/atlas/PriceTypeTiles";
import BhkTiles from "@/components/atlas/BhkTiles";
import HeatDotMap from "@/components/atlas/HeatDotMap";
import { heatPoints } from "@/lib/boards/heat";
import { heatUniverse } from "@/lib/boards/heat-data";
import { areaPointsFor, CITY_PAGES_WITHOUT_POINT, OSM_CITY_POINTS } from "@/lib/coords-osm";
import { districtMarket, MIXED_POINT_CREDIT, scopeNote } from "@/lib/district-markets";

const AHMEDABAD_WARD_NOTE = "Ward outlines: AMC wards as of 2016 (DataMeet, CC BY-SA 2.5 India). Areas added to the city in 2020, such as Bopal, are outside these outlines. Wards are not Atlas areas: the dots are areas and link to their pages.";
import { unitSupplyView } from "@/lib/boards/supply";

type Params = { state: string; city: string };

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { state, city } = await params;
  const data = await loadCity(state, city);
  if (state === "gujarat" && city === "gift-city") {
    // its own summary: only measures the page has (GujRERA projects by zone, two sources' asking rates, zone footprint)
    const description = "GIFT City, Gandhinagar: GujRERA-registered projects by zone with declared completion dates, two sources' apartment asking rates, the 886-acre zone plan. Sourced, dated.";
    return {
      title: "GIFT City market overview, Gujarat",
      description,
      alternates: { canonical: `/${state}/${city}` },
      openGraph: { title: "GIFT City market overview", description, url: `/${state}/${city}`, siteName: "Growth Atlas", type: "website", locale: "en_IN" },
      robots: robotsMeta(placeRobots(await cityIsIndexable(state, city, data.localities.length))),
    };
  }
  const asking = askingDescription(askingBlocks(await getCityAsking(state, city).catch(() => null), data.city ?? city));
  return {
    title: `${data.city ?? city}, ${data.stateName}`,
    description: data.localities.length === 0
      ? `${data.city}, ${data.stateName}: city price direction from the registered-transaction and lender-valuation indices.${asking || " Locality data is not tracked yet."}`
      : `${data.city}, ${data.stateName}: ${data.localities.length} localities with GujRERA project counts, registered-transaction direction and asking-price ranges where the evidence supports one.`,
    alternates: { canonical: `/${state}/${city}` },
    robots: robotsMeta(placeRobots(await cityIsIndexable(state, city, data.localities.length))),
  };
}

export default async function CityPage({ params }: { params: Promise<Params> }) {
  const { state, city } = await params;
  if (state === "gujarat" && city === "gift-city") return await settle(<GiftCityRoute state={state} />); // its own data-led composition
  const areaCity = (await getAreaCities().catch(() => null))?.cities.find((c) => c.state === state && c.slug === city) ?? null;
  if (state === "gujarat" || areaCity) { // any city that has published areas gets this one composition; each block still renders only when its own data exists
    const stateName = areaCity?.state_name ?? "Gujarat";
    // area-level city: Nash's reference board "3 · City — Ahmedabad", values live from the API
    const [d, units, notices, bhk, ctxFull, marketRates, areaMktRaw, locRaw, pipeData] = await Promise.all([
      cityData(state, stateName, city),
      getUnitSupply("district", districtSlug(districtOfCity(city, city))).catch(() => null),
      getPlanningNotices(city).catch(() => null),
      getBhk("city", `${state}/${city}`).catch(() => null),
      getCityContext(state, city).catch(() => null), // government and market context (404 until published)
      getCityMarketRates(state, city).catch(() => null), // anonymous asking-rate benchmarks (404 until published)
      getCityMarket(city).catch(() => null), // used only when the city has reviewed areas; started with the first wave so it costs no extra round trip
      getCityLocalities(city).catch(() => null),
      getGujraPipeline().catch(() => null), // GujRERA project pipeline: one cached dataset fetch (a few rows) feeds the districts that have it
    ]);
    const district = districtOfCity(city, d.name); // the district whose register this city page reads (usually the city's own name)
    // second wave: everything that needs the resolved city name, fetched together (a serial chain of ten calls was the page's server time)
    const [glance, marketCities, cmpRows, rbiC, nhbC, dsup, growth, stats, jantri, profile, psf] = await Promise.all([
      getGujaratGlance(d.name).catch(() => null), // rendered synchronously in the hero (see GujaratListingsLinkView)
      d.cityOnly ? getMarketCities("sale", "residential", "flat") : Promise.resolve(null),
      getGujaratCityRows(d.name).catch(() => null), // Gujarat summaries only
      getIndexSeries("rbi_hpi", "city", d.name).catch(() => null),
      getIndexSeries("nhb_residex", "city", d.name).catch(() => null),
      getDistrictSupply(districtSlug(district)).catch(() => null),
      getAreaGrowth(city).catch(() => null),
      getStateStats(state).catch(() => null),
      getJantri(district).catch(() => null), // statutory land rates: absent (404) until published
      getProjectProfile(city).catch(() => null), // declared build time, project scale and new starts per area (GujRERA register)
      getAreaPsf(city).catch(() => null), // typical flat asking per sq ft per area
    ]);
    // heat map: areas of this city when it has reviewed areas, else this city among the state's cities (accented)
    const areaMkt = d.cityOnly ? null : areaMktRaw;
    const locList = d.cityOnly ? [] : locRaw?.localities ?? [];
    const priceItems = d.cityOnly
      ? heatUniverse([...Object.keys(OSM_CITY_POINTS), ...CITY_PAGES_WITHOUT_POINT], ((cards) => (n: string) => cards.find((c) => c.city === n && c.state === stateName))(marketCities?.cities ?? []), (n) => `/gujarat/${slugify(n)}`)
      : ((locs) => heatUniverse(locs.map((l) => l.name), (n) => areaMkt?.areas?.find((a) => a.name === n)?.sale, (n) => { const l = locs.find((x) => x.name === n); return l ? `/${state}/${city}/${l.slug}` : undefined; }))(locList);
    // no area has a flat range but areas carry dated, uniquely matched GujRERA project counts: the map shows THOSE, labelled
    // as registered projects (not units, listings, demand or prices); colour and size = count, grey = no count
    const projectsMode = !d.cityOnly && !priceItems.some((i) => i.value != null) && locList.some((l) => (l.supply.projects.value ?? 0) > 0);
    const items = projectsMode
      ? locList.map((l) => {
          const v = l.supply.projects.value;
          return { name: l.name, value: v, n: v ?? 0, href: `/${state}/${city}/${l.slug}`, valueText: v != null ? `${inr(v)} ${v === 1 ? "project" : "projects"}` : "No count yet", basis: v != null ? "GujRERA, matched address" : null, asOf: l.supply.projects.as_of ?? null,
            tip: v != null ? `${l.name}: ${inr(v)} registered projects matched by GujRERA address${l.supply.projects.as_of ? `, as of ${dmy(l.supply.projects.as_of)}` : ""}` : `${l.name}: no project count yet` };
        })
      : priceItems;
    const heat = heatPoints(items, d.cityOnly ? OSM_CITY_POINTS : areaPointsFor(d.name));
    const points = heat.points.map((p) => (d.cityOnly && p.name === d.name ? { ...p, accent: true } : p));
    // an area map is a PRICE map only when some area has a flat range; otherwise it is a neutral "where the areas are" map
    const priced = d.cityOnly || (!projectsMode && items.some((i) => i.value != null));
    const market = state === "gujarat" ? districtMarket(city) : null;
    const scope = market ? ` ${scopeNote(market)}` : "";
    const mixedPoints = Boolean(market) || (state === "gujarat" && city === "ahmedabad"); // OSM place points plus GeoNames ones: one predicate for the map credit AND the source line
    // colour steps are quintiles of the PLACED areas of THIS city only: give each step's real count range (never compare
    // a dark dot here with a dark dot in another city; the table's dated exact counts are the anchor)
    const binRanges = projectsMode
      ? [0, 1, 2, 3, 4].map((b) => { const v = points.filter((p) => p.bin === b).map((p) => items.find((i) => i.name === p.name)?.value).filter((x): x is number => x != null); return v.length ? (Math.min(...v) === Math.max(...v) ? `${inr(Math.min(...v))}` : `${inr(Math.min(...v))}–${inr(Math.max(...v))}`) : null; }).filter((x): x is string => x !== null)
      : undefined;
    const mapCard = items.length ? await settle(
      <HeatDotMap
        title={d.cityOnly ? (points.some((p) => p.accent) ? `Where ${d.name} sits among ${stateName} cities` : `${stateName} city overview`) : priced ? `Flat asking prices across ${d.name}` : projectsMode ? `Registered projects across ${d.name} areas` : `Where the ${d.name} areas are`}
        sub={d.cityOnly ? (points.some((p) => p.accent) ? `Each dot is a ${stateName} city; ${d.name} is highlighted.` : `${d.name} has no checked map point yet; other ${stateName} cities are shown for context.`) : priced ? `Each dot is an area; size: listings; grey: no flat range yet.${scope}` : projectsMode ? `Colour and size: registered projects matched to the area by GujRERA address (projects, not units, listings, demand or prices). No area has a flat asking range yet.${scope}` : `Each dot opens an area page. No area has a flat asking range yet, so dots are neutral: this map shows locations, not prices.${scope}`}
        label={d.cityOnly ? `${stateName} cities by flat asking band midpoint` : priced ? `${d.name} areas by flat asking band midpoint` : projectsMode ? `${d.name} areas by registered projects` : `${d.name} area locations`}
        center={d.cityOnly ? [71.7, 22.6] : (OSM_CITY_POINTS[d.name] ?? [71.7, 22.6])} backdrop={d.cityOnly ? { file: "gujarat-districts.json", key: "district" } : city === "ahmedabad" && state === "gujarat" ? { file: "ahmedabad-wards-2016.json", key: "ward", fit: "outline", label: "Dots: area locations (points). Outlines: AMC wards, 2016, context only, not area boundaries", outerLabel: "Beyond the 2016 ward outlines" } : market ? { file: "gujarat-districts.json", key: "district", only: market.district, label: `Dots: area locations (points). Outline: ${market.district} district (Survey of India), context only` } : undefined} context={city === "ahmedabad" && state === "gujarat" ? { polygons: { url: "/geo/ahmedabad-wards-2016.json", kind: "wards", context: true, credit: "Wards: AMC 2016 via DataMeet (CC BY-SA 2.5 India)" }, note: AHMEDABAD_WARD_NOTE, creditHref: "/data-credits#ahmedabad-ward-outlines" } : undefined} emptyNote={`None of ${d.name}'s areas has a checked map point yet; all ${items.length} are listed in the table.`} zoom={d.cityOnly ? 6.2 : 10.2}
        neutral={!priced && !projectsMode} projects={projectsMode} binRanges={binRanges} points={points} unplaced={heat.unplaced} rows={items.map((i) => ({ name: i.name, href: i.href, value: i.valueText, n: i.n, basis: i.basis, asOf: i.asOf }))}
        pointCredit={mixedPoints ? MIXED_POINT_CREDIT : undefined}
        source={`${priced ? "Asking prices from listings; each row in the table carries its own collection date" : projectsMode ? "Matched registered-project counts from the GujRERA export; each row carries its as-of date; no area has a flat asking range yet" : "No area has a flat asking range yet; area pages carry dated GujRERA project data where matched"} · positions: OpenStreetMap place points (ODbL)${mixedPoints ? " and GeoNames (CC BY 4.0)" : ""}`} />
    ) : null;
    const uv = unitSupplyView(units, `${district} district`);
    const unitBlock = <UnitSupplyBlock v={uv} notices={notices?.items} scopeNote={uv ? `District-wide GujRERA filings. Each area page shows only the projects matched to that area.` : undefined} />;
    // Ahmedabad pilot (Nash 2026-11-27): the full City brief, after Bopal. Other cities keep the existing blocks until the pilot is approved.
    const pilot = true; // Template 1 (2026-11-30, Nash): the Ahmedabad composition for EVERY Gujarat city; each block renders only when this city has its data
    // one fetch of this city's published source summaries feeds BOTH the hero tab jump and the panel; both appear only when >= 2 sources share a day
    // GujRERA project pipeline: one cached dataset fetch (a few rows) feeds the districts that have it; the city page shows its own district, or nothing
    const pipe = pipeData ? pipelineFor(pipeData.rows, pipeData.coverage, district, slugify) : null;
    const cmp = state === "gujarat" ? sourceCompare(cmpRows?.rows ?? []) : null; // Gujarat summaries only: no request, tab or panel for another state's city

    const nameOf = new Map(locList.map((l) => [l.slug, l.name]));
    const growthRows: GrowthRow[] = (growth?.areas ?? []).flatMap((g) => (nameOf.has(g.slug) ? [{ slug: g.slug, name: nameOf.get(g.slug) as string, href: `/${state}/${city}/${g.slug}`, total: g.total, future: g.future_completion, started: g.started, before: g.before }] : []));
    const asOfD = dsup?.as_of ?? null;
    const pseudo = dsup ? ({ name: d.name, city: d.name, slug: city, supply: { projects: { value: dsup.projects_total, as_of: asOfD }, projects_future_completion: { value: null, as_of: asOfD } }, rera_as_of: asOfD,
      supply_by_start_year: dsup.supply_by_start_year, supply_by_completion_year: dsup.supply_by_completion_year, types: dsup.types }) as unknown as LocalityPage : null;
    const scopeD = `${district} district`;
    const tableRows: AreaRow[] = pilot ? locList.map((l) => {
      const a = areaMkt?.areas?.find((x) => x.slug === l.slug);
      const mid = (c: MarketCard | null | undefined) => (c ? (c.typical_low != null && c.typical_high != null ? (c.typical_low + c.typical_high) / 2 : c.low != null && c.high != null ? (c.low + c.high) / 2 : null) : null);
      const bt = priceTile(a?.sale ?? null, "total"), rt = priceTile(a?.rent ?? null, "month");
      return { slug: l.slug, name: l.name, buy: bt ? bt.typical : null, buyKey: mid(a?.sale), rent: rt ? rt.typical : null, rentKey: mid(a?.rent), listings: a?.sale?.n_listings ?? null, projects: l.supply.projects.value, future: l.supply.projects_future_completion?.value ?? null };
    }) : [];
    const wall = (part: "strip" | "prices" | "supply" | "builders") => (
      <CityDashboard part={part} profile={profile} psf={psf} name={d.name} base={`/${state}/${city}`} district={district} areas={areaMkt?.areas ?? []} totalAreas={locList.length} listings={d.usableN} priceAsOf={d.asOf}
        rbi={rbiC?.points ?? []} nhb={nhbC?.points ?? []} dsup={dsup} pipe={pipe} units={units} bhk={bhk} stats={stats} jantri={jantri} areaNames={locList.map((l) => ({ name: l.name, href: `/${state}/${city}/${l.slug}` }))} cards={areaMkt?.cards ?? []} portals={cmp} locProjects={locList.map((l) => ({ name: l.name, href: `/${state}/${city}/${l.slug}`, projects: l.supply.projects.value ?? 0 }))}
        growth={[...growthRows].sort((a, b) => b.started["3"] - a.started["3"]).map((g) => ({ name: g.name, href: g.href, started3: g.started["3"], total: g.total }))} />
    );
    const dash = pilot ? wall("strip") : null;
    // what this city does not have yet: hidden blocks are listed once, at the end (never an empty chart in the page)
    const named = (promoters.districts as Record<string, { named: number }>)[district]?.named ?? 0;
    const missing: MissingBlock[] = [
      d.cityOnly || tableRows.length === 0 ? { block: "Area prices, map and area ranking", why: "No reviewed areas with asking prices in this city yet." } : null,
      !cmp ? { block: "Source comparison", why: "Fewer than two sources have listings on the same day here." } : null,
      !(rbiC?.points?.length || nhbC?.points?.length) ? { block: "Price direction", why: "No RBI house price index or NHB RESIDEX series is published for this city." } : null,
      !dsup ? { block: "Registered projects: start years, types, completion years", why: "No GujRERA project register export for this district yet." } : null,
      !pipe ? { block: "Project pipeline", why: "No recorded-status pipeline for this district yet." } : null,
      !units ? { block: "Units, due years and bookings", why: "No GujRERA unit inventory for this district yet." } : null,
      !growthRows.length ? { block: "Where supply is growing", why: "No area has enough registered projects to rank." } : null,
      !jantri?.rows?.length ? { block: "Statutory (Jantri) rates", why: "Jantri rates are collected district by district and not for this one yet." } : null,
      !psf?.areas?.length ? { block: "Carpet and super built-up prices", why: "No area has 10+ listings on a stated area basis." } : null,
      named === 0 ? { block: "Who is building", why: "Promoter names have not been read for this district yet." } : null,
    ].filter((m): m is MissingBlock => m !== null);
    // Order (top to bottom), after the board's own hero, map, source compare, prices, trend and ranked areas (2026-11-30 review, docs/platform/CITY_PAGE_REVIEW_20261130.md):
    // all areas compared -> what the prices imply -> why the price cue -> 1/3/5/10 years -> signals -> the supply group (pipeline, starts and types,
    // completion years, units, growth by area) -> developers. Each fact appears once.
    const pipelineBlock = pipe ? <div style={{ paddingTop: "48px" }}><CityProjectPipeline p={pipe} city={d.name} /></div> : null;
    const extra = pilot ? (
      <>
        {tableRows.length > 0 ? <section style={{ padding: "48px 0 0" }}><div className="b-w"><AreasTable rows={tableRows} base={`/${state}/${city}`} name={d.name} basis={`Asking prices from listings (typical = middle 80%; a dash = no range yet) · registered projects matched to the area by GujRERA address · ${dmy(asOfD)}. Counts are projects and listings, not units or demand.`} /></div></section> : null}
        {wall("prices")}
        {d.cityOnly ? null : <section style={{ padding: "16px 0 0" }}><div className="b-w"><PriceAbout id="why-price" /></div></section>}
        {pseudo && rbiC ? <DevelopmentWindows loc={pseudo} rbi={rbiC.points} scope={scopeD} /> : null}
        {pseudo ? <Signals loc={pseudo} cards={areaMkt?.cards ?? []} cityCards={[]} units={uv} scope={scopeD} /> : null}
        {pipelineBlock}
        {pseudo ? <AreaSupplyInsights loc={pseudo} districtTotal={null} scope={scopeD} /> : null}
        {wall("supply")}
        {unitBlock}
        {growthRows.length ? <GrowingAreas rows={toClientRows(growthRows)} base={`/${state}/${city}`} city={d.name} now={growth!.now} asOf={dmy(growth!.as_of)} scopeNote={(() => {
          // derived from lib/area-district.ts (the one list of market areas that lie in another district), so the copy follows the data
          const out = growthRows.map((r) => ({ r, n: districtNote(d.name, r.name) })).filter((x) => x.n !== null);
          if (!out.length) return undefined;
          const districts = [...new Set(out.map((x) => x.n!.district))].join(" and ");
          return `Scope: the ${d.name} market lists some areas that lie in ${districts} district: ${out.map((x) => `${x.r.name} (${x.r.total} ${x.r.total === 1 ? "project" : "projects"})`).join(", ")}. The district-wide supply blocks above count ${d.name} district only.`;
        })()} /> : null}
        {wall("builders")}
        {marketRates ? <MarketRatesGroup name={d.name} data={marketRates} /> : null}
        {ctxFull ? <CityContextGroup name={d.name} stateName={d.stateName} context={ctxFull} /> : null}
        <DevelopersBlock district={district} scopeName={district} basePath={`/${state}/${city}`} />
        <DataCoverage name={d.name} missing={missing} />
      </>
    ) : unitBlock;
    if (market && !d.cityOnly && districtReportsOn()) {
      // the shared page template (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md): district-market cities use the report kit, not the price-first board
      const [rbiS, nhbS, districts] = await Promise.all([
        getIndexSeries("rbi_hpi", "city", d.name).catch(() => null),
        getIndexSeries("nhb_residex", "city", d.name).catch(() => null),
        getDistricts(state).catch(() => null),
      ]);
      const row = districts?.districts.find((x) => slugify(x.district) === city);
      return (
        <>
          <DistrictCityReport state={state} city={city} name={d.name} stateName={stateName} localities={locList} districtTotal={row?.projects_total ?? null} districtFuture={row?.projects_future_completion ?? null}
          asOf={districts?.export_coverage?.as_of ?? null} listings={d.usableN} flatRange={d.kAreaRangesLabel.includes("whole city") ? d.kAreaRanges : null} typeRows={d.noPrices ? [] : d.typeRows} priceAsOf={d.asOf} bhk={bhk} rbi={rbiS?.points ?? []} nhb={nhbS?.points ?? []} units={uv} notices={notices?.items ?? []} mapCard={mapCard} />
          {await settle(<GujaratListingsLink city={d.name} />)}
        </>
      );
    }
    const crumbsC = [{ name: "India", path: "/" }, { name: stateName, path: `/${state}` }, { name: d.name, path: `/${state}/${city}` }];
    return (
      <>
        {[placeLd(d.name, `/${state}/${city}`, "City", crumbsC[1]), breadcrumbLd(crumbsC)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
        <div className={`tpl-board tpl-city${d.cityOnly ? " tpl-city-only" : ""}${d.noPrices ? " tpl-no-prices" : ""}`}><CityBoard v={{ ...d, extra, dash, heroNote: <GujaratListingsLinkView g={glance} city={d.name} compact />, portalCompare: cmp ? <CityPortalCompare city={d.name} data={cmp} /> : null, pipeline: pilot ? null : pipe ? <CityProjectPipeline p={pipe} city={d.name} /> : null, mapCard, pricesNode: pilot && areaMkt?.cards?.length ? <PriceChartsColumns cards={areaMkt.cards} name={d.name} /> : undefined, indexNode: pilot && rbiC ? <CityIndexCard city={d.name} area={d.name} rbi={rbiC.points} nhb={nhbC?.points ?? []} /> : undefined, tabsExtra: <>{bhk && (Object.keys(bhk.sale).length || Object.keys(bhk.rent).length) ? <a href="#bhk" style={{ padding: "14px 16px", fontSize: "14px", fontWeight: 600, color: "var(--k-text-C9D4E0)", textDecoration: "none" }}>Bedrooms</a> : null}{cmp ? <a href="#portal-compare" data-compare-tab="" style={{ padding: "14px 16px", fontSize: "14px", fontWeight: 600, color: "var(--k-text-C9D4E0)", textDecoration: "none" }}>Compare sources</a> : null}{pipe ? <a href="#project-pipeline" data-pipeline-tab="" style={{ padding: "14px 16px", fontSize: "14px", fontWeight: 600, color: "var(--k-text-C9D4E0)", textDecoration: "none" }}>Project pipeline</a> : null}</>, typeTiles: pilot && areaMkt?.cards?.length ? <BhkTiles data={bhk} where={d.name} /> : <><PriceTypeTiles rows={d.typeRows} asOf={d.asOf} /><BhkTiles data={bhk} where={d.name} /></> }} /></div>
      </>
    );
  }
  const data = await loadCity(state, city);
  const name = data.city ?? city;
  const stateCities = await getStateCities(state);
  const indices = stateCities?.cities.find((c) => c.city === name)?.indices ?? [];
  const cityPrice = stateCities?.cities.find((c) => c.city === name)?.price;
  const rbi = indices.find((i) => i.measure === "rbi_hpi"), nhb = indices.find((i) => i.measure === "nhb_residex");
  const cityMarket = await getCityMarket(city);
  const asking = askingBlocks(await getCityAsking(state, city).catch(() => null), name); // city-level source asking prices, only when published
  const cards = await withTypedPrices(name, data.localities); // each locality's lead range: flat, else house, else plot
  const withCount = cards.filter((c) => c.supply.projects.value !== null);
  const top = [...withCount].sort((a, b) => (b.supply.projects.value ?? 0) - (a.supply.projects.value ?? 0))[0];
  const total = withCount.reduce((a, c) => a + (c.supply.projects.value ?? 0), 0);
  const asOf = cards.find((c) => c.supply.projects.as_of)?.supply.projects.as_of ?? null;
  const gate = data.city_gate;
  // A named locality range keeps the hero from reading as blank when ranges exist; it is one locality, never a citywide blend.
  const priced = cards.filter((c) => hasPrice(c.price));
  const spot = [...priced].sort((a, b) => (b.supply.projects.value ?? 0) - (a.supply.projects.value ?? 0))[0];
  const crumbs = [{ name: "India", path: "/" }, { name: data.stateName, path: `/${state}` }, { name, path: `/${state}/${city}` }];
  const lds = [placeLd(name, crumbs[2].path, "City", crumbs[1]), breadcrumbLd(crumbs), datasetLd(`RBI house price index, ${name}`, crumbs[2].path, rbi ? [rbi] : [])].filter((x): x is Record<string, unknown> => x !== null);

  const rbiChip = { v: rbi?.yoy_pct != null ? pct(rbi.yoy_pct) : MISSING, k: "Direction, registered deals, over the year", s: rbi ? `RBI, ${fmtPeriod(rbi.period, rbi.provisional)}` : "No city index yet", src: rbi ? `RBI house price index, ${fmtPeriod(rbi.period, rbi.provisional)}${yoyLabel(rbi) ? `, ${yoyLabel(rbi)}` : ""}. NHB RESIDEX: ${nhb?.yoy_pct != null ? pct(nhb.yoy_pct) : "not known"}.` : "No city index yet." };
  if (cards.length === 0) {
    // index-only city: the price indices cover it, no locality data exists yet. A valid page (search offers it), never a 404.
    const nhbChip = { v: nhb?.yoy_pct != null ? pct(nhb.yoy_pct) : MISSING, k: "Lender valuations, over the year", s: nhb ? `NHB RESIDEX, ${fmtPeriod(nhb.period, nhb.provisional)}` : "No lender-valuation index", src: nhb ? `NHB RESIDEX, lender valuations, ${fmtPeriod(nhb.period, nhb.provisional)}${yoyLabel(nhb) ? `, ${yoyLabel(nhb)}` : ""}.` : "No lender-valuation index." };
    return (
      <>
        {lds.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
        <Breadcrumbs crumbs={crumbs} />
        <h1>{name}</h1>
        <Hero
          claim={asking.length ? `${name}: asking prices, listing depth, price direction` : cityIndexClaim(name)}
          actions={<nav className="jump" data-hero="actions" aria-label="Where to next"><Link href={`/${state}#cities`}>Compare {data.stateName} cities</Link><Link href="/#explore">India map</Link></nav>}
          chips={[rbiChip, nhbChip]}
          caveat={asking.length ? undefined : <>{name} is covered by the national price indices only. Locality pages, project counts and price ranges open as local data arrives.</>}
          price={asking.length ? undefined : { k: "Price level (₹ per sqft)", v: MISSING, n: <>No price range for this city yet.</> }}
        />
        {await (async () => {
          // Template 2: a city with source listing summaries but no areas or register yet (Nash 2026-11-30)
          const [mine, everyone, rbiS, nhbS, detail, context, rates] = asking.length ? await Promise.all([
            getCityAsking(state, city).catch(() => null), getAllCityAsking().catch(() => null),
            getIndexSeries("rbi_hpi", "city", name).catch(() => null), getIndexSeries("nhb_residex", "city", name).catch(() => null),
            getCityListingDetail(state, city).catch(() => null), getCityContext(state, city).catch(() => null), getCityMarketRates(state, city).catch(() => null),
          ]) : await Promise.all([
            Promise.resolve(null), Promise.resolve(null),
            getIndexSeries("rbi_hpi", "city", name).catch(() => null), getIndexSeries("nhb_residex", "city", name).catch(() => null),
            Promise.resolve(null), getCityContext(state, city).catch(() => null), Promise.resolve(null),
          ]);
          const table = <CityAskingPrices blocks={asking} where={name} />;
          return mine && mine.rows.length ? <CityLevelReport name={name} rows={mine.rows} coverage={mine.coverage ?? []} all={everyone?.rows ?? []} rbi={rbiS?.points ?? []} nhb={nhbS?.points ?? []} detail={detail} context={context} rates={rates} stateName={data.stateName} reference={table} /> : asking.length ? table : <CityIndexOnly name={name} stateName={data.stateName} rbi={rbiS?.points ?? []} nhb={nhbS?.points ?? []} context={context} />;
        })()}
        {state === "delhi" && city === "delhi" ? await settle(<DelhiCivicBlock state={state} city={city} />) : null}
      </>
    );
  }

  const plotted = localityDots(cards, name, state, city); // caption only when dots are actually drawn
  return (
    <>
      {lds.map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <Breadcrumbs crumbs={crumbs} />
      <h1>{name}</h1>
      <Hero
        side={<MarketHeroCard market={cityMarket} where={name} />}
        claim={cityClaim(name, cards.length, gate?.localities_range_or_better ?? 0)}
        actions={<nav className="jump only-narrow" data-hero="actions" aria-label="Jump to a section"><a href="#explore">Localities and map</a></nav>}
        chips={[
          rbiChip,
          { v: withCount.length ? inr(total) : count(null), k: "registered projects matched to a locality", s: `GujRERA, ${dmy(asOf)}`, src: `GujRERA export of ${dmy(asOf)}. ${withCount.length} of ${cards.length} localities matched; projects, not units.` },
        ]}
        caveat={<>{top ? `${top.name} has the most registered projects. ` : ""}Each count is projects whose GujRERA address names the locality, once. {gate ? `${gate.localities_range_or_better} of ${gate.localities_known} localities have a price range.` : "No locality has a price range yet."}{" "}
          <details className="alt"><summary>How addresses are matched</summary><p className="sub">The longest locality name wins (South Bopal before Bopal). A project is counted in one locality only; addresses naming two or more localities wait in a review queue and are not counted twice.</p></details></>}
        price={spot
          ? { k: `${spot.name} ${spot.price.ptype && spot.price.ptype !== "flat" ? `${spot.price.ptype} ` : "flat "}asking range (₹ per sqft)`, v: formatPriceTyped(spot.price).replace(/^(House|Plot) /, ""), n: (<><WhyStatus id="why-price" price={spot.price} extra={<p className="sub" style={{ margin: "4px 0 0" }}>One locality, not a citywide rate. {priced.length === 1 ? "It is the only locality" : `${priced.length} localities`} with a range: <a href="#explore">see the list</a>.</p>} /></>) }
          : { k: "Price level (₹ per sqft)", v: MISSING, n: (<>No price range for this city yet. See locality pages as ranges open.<WhyStatus id="why-price" price={cityPrice ?? { tier: "coming_soon", status_reasons: ["no_independent_asking_price"], ptype: null, area_basis: null, date_basis: null }} /></>) }}
      />
      <MarketBlocks market={cityMarket} where={name} />
      <CityAskingPrices blocks={asking} where={name} />
      {state === "delhi" && city === "delhi" ? await settle(<DelhiCivicBlock state={state} city={city} />) : null}
      <div id="explore"><LocalityExplorer cards={cards} city={name} previewNode={<><MapPreview preview={await boundaryPreview({ file: "districts.json", key: "district", bbox: await bboxOfOne("districts.json", "district", cityDistrict(name)), only: cityDistrict(name), highlight: cityDistrict(name) })} dots={plotted.dots} />{plotted.dots.length > 0 && <p className="sub">Each dot opens its area page. Grey dot: a checked position whose project count is not known yet.{plotted.unplaced.length > 0 ? ` ${plotted.unplaced.length} ${plotted.unplaced.length === 1 ? "area has" : "areas have"} no checked position and ${plotted.unplaced.length === 1 ? "is" : "are"} in the list below.` : ""}</p>}{cityDistrict(name) !== name && <p className="sub">Shown on the {cityDistrict(name)} district boundary: {name} has no published city boundary.</p>}</>} /></div>
    </>
  );
}
