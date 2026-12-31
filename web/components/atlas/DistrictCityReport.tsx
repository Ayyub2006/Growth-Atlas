/* City report for the district-market cities (Surat, Vadodara, Rajkot, Gandhinagar, Bhavnagar, Valsad, Anand): the second adopter of the shared
   page template (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md). Same kit, shell and order as DistrictAreaReport: hero + KPIs + nav, map,
   ranking, units/notices, city index (RBI and NHB apart; the group is omitted when neither series exists), area directory, sources.
   Every chart has its table; every footer says what is true of its measure. Nothing here is a price claim. */
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import BhkTiles from "@/components/atlas/BhkTiles";
import PriceTypeTiles, { type TypeTileRow } from "@/components/atlas/PriceTypeTiles";
import UnitSupplyBlock from "@/components/atlas/UnitSupplyBlock";
import BarsList from "@/components/report/BarsList";
import BoardHeader from "@/components/report/BoardHeader";
import IndexLine from "@/components/report/IndexLine";
import KpiStrip from "@/components/report/KpiStrip";
import ReportBlock, { H } from "@/components/report/ReportBlock";
import SectionNav from "@/components/report/SectionNav";
import SourcesDetails from "@/components/report/SourcesDetails";
import type { BhkBands, IndexNumber, LocalityCard, PlanningNotice } from "@/lib/api";
import { districtMarket, scopeNote } from "@/lib/district-markets";
import { dmy, fmtPeriod, inr } from "@/lib/format";
import { breadcrumbLd, ldScript, placeLd, type Crumb } from "@/lib/seo";
import type { UnitSupplyView } from "@/lib/boards/supply";

export type DistrictCityReportProps = {
  state: string; city: string; name: string; stateName: string; localities: LocalityCard[]; districtTotal: number | null; districtFuture: number | null;
  asOf: string | null; listings: number | null; flatRange: string | null; typeRows: TypeTileRow[]; priceAsOf: string; bhk: BhkBands | null; rbi: IndexNumber[]; nhb: IndexNumber[]; units: UnitSupplyView | null; notices: PlanningNotice[]; mapCard: React.ReactNode;
};

const cell = { padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" } as const;
const head = { textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" } as const;
const pc = (n: number, d: number) => (n / d < 0.01 ? "<1%" : `${Math.round((n / d) * 100)}%`);

export default function DistrictCityReport({ state, city, name, stateName, localities, districtTotal, districtFuture, asOf, listings, flatRange, typeRows, priceAsOf, bhk, rbi, nhb, units, notices, mapCard }: DistrictCityReportProps) {
  const market = districtMarket(city);
  const crumbs: Crumb[] = [{ name: "India", path: "/" }, { name: stateName, path: `/${state}` }, { name, path: `/${state}/${city}` }];
  const date = asOf ? dmy(asOf) : null;
  const counted = localities.filter((l) => (l.supply.projects.value ?? 0) > 0).sort((a, b) => (b.supply.projects.value ?? 0) - (a.supply.projects.value ?? 0));
  const matched = counted.reduce((a, l) => a + (l.supply.projects.value ?? 0), 0);
  const top = counted.slice(0, 10);
  const series = ([["RBI house price index", rbi, "RBI house price index (registered transactions)"], ["NHB RESIDEX", nhb, "NHB RESIDEX (lender valuations)"]] as const).filter(([, pts]) => pts.length > 0);
  const missing = series.length === 2 ? null : series.length === 0 ? "RBI house price index or NHB RESIDEX" : series[0][0] === "NHB RESIDEX" ? "RBI house price index" : "NHB RESIDEX";
  // the city-level asking evidence (listings n, flat range, type tiles, BHK) is kept as its OWN group: it is city / district-market level, never an area price
  const hasPrices = typeRows.some((r) => r.buy || r.rent) && listings != null;
  const hasUnits = !!units || notices.length > 0;
  const nav: [string, string][] = [["#map", "Areas map"], ...(top.length ? [["#ranking", "Largest areas"] as [string, string]] : []), ...(hasPrices ? [["#prices", "City prices"] as [string, string]] : []), ...(hasUnits ? [["#units", "Units"] as [string, string]] : []), ...(series.length ? [["#index", "City index"] as [string, string]] : []), ["#areas", "All areas"], ["#sources", "Sources"]];
  return (
    <>
      {[placeLd(name, crumbs[2].path, "City", crumbs[1]), breadcrumbLd(crumbs)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <div className="tpl-board tpl-city tpl-city-report" data-city-report="">
        <BoardHeader />
        <div className="b-w" style={{ display: "grid", gap: "20px", padding: "16px 24px 48px" }}>
          <Breadcrumbs crumbs={crumbs} />
          <header style={{ display: "grid", gap: "8px" }}>
            <span className="b-e" style={{ color: "var(--k-text-FFC857)", fontSize: "13px", fontWeight: 700, letterSpacing: ".04em" }}>{name} district market · city report</span>
            <h1 className="b-h" style={{ fontSize: "clamp(34px, 6vw, 56px)", fontWeight: 700, lineHeight: 1.05 }}>{name}</h1>
            {market && <p className="b-src" style={{ margin: 0, maxWidth: "640px" }}>{scopeNote(market)}</p>}
          </header>
          <a href="#map" data-explore-map="" style={{ display: "inline-flex", alignItems: "center", minHeight: "44px", width: "fit-content", fontWeight: 700, textDecoration: "underline" }}>Explore areas map ↓</a>
          <KpiStrip tiles={[
            ...(hasPrices ? [{ wide: true, v: flatRange ?? inr(listings ?? 0), label: flatRange ? "flat asking range, whole city" : "usable listings", sub: `City level, not an area price · ${inr(listings ?? 0)} usable listings · as of ${priceAsOf}` }] : []),
            { v: districtTotal != null ? inr(districtTotal) : inr(matched), label: districtTotal != null ? `registered projects, ${name} district` : "registered projects matched to an area", sub: `GujRERA${date ? ` · ${date}` : ""} · projects, not units` },
            { v: districtFuture != null ? inr(districtFuture) : "–", label: "list a future completion date", sub: districtTotal && districtFuture != null ? `${pc(districtFuture, districtTotal)} of ${inr(districtTotal)} · planned, not delivery` : "planned, not delivery" },
            { v: inr(counted.length), label: "named areas with a matched project", sub: districtTotal ? `${inr(matched)} of ${inr(districtTotal)} projects (${pc(matched, districtTotal)}) matched` : `${inr(matched)} projects matched` },
          ]} />
          <SectionNav items={nav} />

          <div id="map" style={{ scrollMarginTop: "16px" }}>{mapCard}</div>

          {top.length > 0 && (
            <ReportBlock id="ranking" title={`Largest areas in ${name}`} takeaway={`${top[0].name} has the most matched projects (${inr(top[0].supply.projects.value ?? 0)}).`}
              basis={{ kind: "projects", matched, total: districtTotal, measure: `matched to a named area, top ${top.length} shown`, date }}
              table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Area</th><th style={head}>Matched projects</th></tr></thead><tbody>{top.map((l) => <tr key={l.slug}><td style={cell}><Link href={`/${state}/${city}/${l.slug}`} style={{ color: "inherit", textDecoration: "underline" }}>{l.name}</Link></td><td style={cell}>{inr(l.supply.projects.value ?? 0)}</td></tr>)}</tbody></table>}>
              <BarsList label={`Largest areas in ${name} by matched registered projects`} rows={top.map((l) => ({ key: l.slug, label: l.name, v: l.supply.projects.value ?? 0, href: `/${state}/${city}/${l.slug}` }))} />
            </ReportBlock>
          )}

          {hasPrices && (
            <section id="prices" style={{ scrollMarginTop: "16px", display: "grid", gap: "10px" }} aria-labelledby="prices-h">
              <H id="prices-h">City asking prices</H>
              <p className="b-src" style={{ margin: 0 }}>Listing-based asking ranges for {name} as a whole ({inr(listings ?? 0)} usable listings, as of {priceAsOf}). They describe the city, not any one area: no {name} area has an asking range yet.</p>
              <PriceTypeTiles rows={typeRows} asOf={priceAsOf} />
              <BhkTiles data={bhk} where={name} />
            </section>
          )}

          <UnitSupplyBlock v={units} notices={notices} scopeNote={units ? `District-wide GujRERA filings. Each area page shows only the projects matched to that area.` : undefined} />

          {series.length > 0 && (
            <section id="index" style={{ scrollMarginTop: "16px", display: "grid", gap: "10px" }} aria-labelledby="index-h">
              <H id="index-h">City index context</H>
              <p className="b-src" style={{ margin: 0 }}>City-level series for {name}, kept apart and never blended. They describe the city, not any one area.</p>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "20px" }}>
                {series.map(([title, pts, source]) => (
                  <ReportBlock key={title} title={title} takeaway="A direction for the city, not rupees per sq ft."
                    basis={{ kind: "index", source, period: fmtPeriod(pts[pts.length - 1].period, pts[pts.length - 1].provisional), coverage: `city level, ${Math.min(pts.length, 16)} points` }}
                    table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Period</th><th style={head}>Index</th></tr></thead><tbody>{pts.slice(-16).map((p) => <tr key={p.period}><td style={cell}>{fmtPeriod(p.period, p.provisional)}</td><td style={cell}>{p.value}</td></tr>)}</tbody></table>}>
                    <IndexLine title={title} pts={pts} />
                  </ReportBlock>
                ))}
              </div>
            </section>
          )}

          <ReportBlock id="areas" title={`All ${name} areas`} takeaway={`${inr(localities.length)} named areas; ${inr(counted.length)} have a matched project. Each opens its own report.`}
            basis={{ kind: "projects", matched, total: districtTotal, measure: "matched to a named area, listed A to Z", date }}>
            <ul className="plain" style={{ columnWidth: "200px", columnGap: "20px", margin: 0, padding: 0, listStyle: "none", display: "block" }}>
              {[...localities].sort((a, b) => a.name.localeCompare(b.name)).map((l) => (
                <li key={l.slug} style={{ breakInside: "avoid" }}>
                  <Link href={`/${state}/${city}/${l.slug}`} data-area-row="" style={{ color: "inherit", display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", minHeight: "44px", padding: "4px 0", borderBottom: "1px solid var(--k-border-1A2B42)" }}>
                    <span style={{ textDecoration: "underline" }}>{l.name}</span>
                    <span className="b-src" style={{ margin: 0 }}>{l.supply.projects.value != null ? inr(l.supply.projects.value) : "none matched"}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </ReportBlock>

          <SourcesDetails lines={[
            <>Projects: {stateName === "Gujarat" ? "Gujarat RERA (GujRERA)" : `${stateName} RERA`} register export{date ? ` of ${date}` : ""}. A project is matched to an area when its register address names that area and no other. Counts are projects, not units, listings, demand or prices.</>,
            <>{market ? scopeNote(market) : ""} Positions on the map are checked place points, never area boundaries; the outline is the district (Survey of India), for context.</>,
            <>Coverage: {districtTotal ? `${inr(matched)} of ${inr(districtTotal)} (${pc(matched, districtTotal)})` : inr(matched)} {name}-district register projects are matched to a named area; the rest have no area in their address or name two areas. Asking ranges are published for {name} as a whole (city level); none is published for an individual area yet.</>,
            <>City index: RBI house price index (registered transactions) and NHB RESIDEX (lender valuations) are different measures, both city level.{missing ? ` No ${missing} series is published for ${name} yet.` : ""}</>,
            <>Declared completion dates are developers&apos; planned dates in the register, not delivery.</>,
          ]} />
        </div>
      </div>
    </>
  );
}
