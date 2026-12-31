/* Area report for the district-market cities (Surat, Vadodara, Rajkot, Gandhinagar, Bhavnagar, Valsad, Anand), the FIRST adopter of the
   shared page template (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md): the same board shell as the state and city pages, built from the
   report kit (components/report/*) in the fixed order: hero + KPIs + nav, activity, pipeline, types, units, bedrooms (samples only), city index
   (RBI and NHB apart, city level), location, projects, neighbours, sources. Nothing here is a price claim. */
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import BhkTiles from "@/components/atlas/BhkTiles";
import AreaRatePanel from "@/components/atlas/AreaRatePanel";
import UnitSupplyBlock from "@/components/atlas/UnitSupplyBlock";
import ProjectCards from "@/components/ProjectCards";
import BarsList from "@/components/report/BarsList";
import Columns from "@/components/report/Columns";
import IndexLine from "@/components/report/IndexLine";
import BoardHeader from "@/components/report/BoardHeader";
import KpiStrip from "@/components/report/KpiStrip";
import ReportBlock, { H } from "@/components/report/ReportBlock";
import SectionNav from "@/components/report/SectionNav";
import SourcesDetails from "@/components/report/SourcesDetails";
import type { BhkBands, CityLocalities, CityMarketRates, IndexNumber, LocalityPage } from "@/lib/api";
import { districtMarket, scopeNote } from "@/lib/district-markets";
import { dmy, fmtPeriod, inr } from "@/lib/format";
import { breadcrumbLd, ldScript, placeLd, type Crumb } from "@/lib/seo";
import type { UnitSupplyView } from "@/lib/boards/supply";

export type DistrictAreaReportProps = {
  state: string; city: string; stateName: string; loc: LocalityPage; cityList: CityLocalities | null; districtTotal: number | null;
  rbi: IndexNumber[]; nhb: IndexNumber[]; bhk: BhkBands | null; units: UnitSupplyView | null; areaCard: React.ReactNode; rates?: CityMarketRates | null;
};

const cell = { padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" } as const;
const head = { textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" } as const;

export default function DistrictAreaReport({ state, city, stateName, loc, cityList, districtTotal, rbi, nhb, bhk, units, areaCard, rates }: DistrictAreaReportProps) {
  const market = districtMarket(city);
  const crumbs: Crumb[] = [{ name: "India", path: "/" }, { name: stateName, path: `/${state}` }, { name: loc.city, path: `/${state}/${city}` }, { name: loc.name, path: `/${state}/${city}/${loc.slug}` }];
  const n = loc.supply.projects.value ?? 0, future = loc.supply.projects_future_completion.value ?? 0, asOf = loc.rera_as_of ?? loc.supply.projects.as_of;
  const date = asOf ? dmy(asOf) : null, thisYear = new Date().toISOString().slice(0, 4);
  const yearRows = (ys: { key: number | string; projects: number }[]) => ys.map((y) => ({ key: String(y.key), v: y.projects })).sort((a, b) => a.key.localeCompare(b.key));
  const start = yearRows(loc.supply_by_start_year), done = yearRows(loc.supply_by_completion_year);
  const sum = (rows: { v: number }[]) => rows.reduce((a, r) => a + r.v, 0);
  const peak = (rows: { key: string; v: number }[]) => rows.reduce((b, r) => (r.v > b.v ? r : b), { key: "", v: 0 });
  const matchedAll = (cityList?.localities ?? []).reduce((a, l) => a + (l.supply.projects.value ?? 0), 0);
  const top = [...(cityList?.localities ?? [])].filter((l) => (l.supply.projects.value ?? 0) > 0).sort((a, b) => (b.supply.projects.value ?? 0) - (a.supply.projects.value ?? 0)).slice(0, 8);
  const bestType = [...loc.types].sort((a, b) => b.projects - a.projects)[0];
  const pk = peak(start);
  // a block with no data is omitted, never shown empty (template rule); the absence is said once in the sources
  const series = ([["RBI house price index", rbi, "RBI house price index (registered transactions)"], ["NHB RESIDEX", nhb, "NHB RESIDEX (lender valuations)"]] as const).filter(([, pts]) => pts.length > 0);
  const missing = series.length === 2 ? null : series.length === 0 ? "RBI house price index or NHB RESIDEX" : series[0][0] === "NHB RESIDEX" ? "RBI house price index" : "NHB RESIDEX";
  const nav: [string, string][] = [["#activity", "Activity"], ["#pipeline", "Pipeline"], ...(series.length ? [["#index", "City index"] as [string, string]] : []), ["#where", "Map"], ["#projects", "Projects"], ["#sources", "Sources"]];
  return (
    <>
      {[placeLd(loc.name, crumbs[3].path, "Place", crumbs[2]), breadcrumbLd(crumbs)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <div className="tpl-board tpl-city tpl-area-report" data-area-report="">
        <BoardHeader />
        <div className="b-w" style={{ display: "grid", gap: "20px", padding: "16px 24px 48px" }}>
          <Breadcrumbs crumbs={crumbs} />
          <header style={{ display: "grid", gap: "8px" }}>
            <span className="b-e" style={{ color: "var(--k-text-FFC857)", fontSize: "13px", fontWeight: 700, letterSpacing: ".04em" }}>{loc.city} district market · area report</span>
            <h1 className="b-h" style={{ fontSize: "clamp(34px, 6vw, 56px)", fontWeight: 700, lineHeight: 1.05 }}>{loc.name}, {loc.city}</h1>
            {market && <p className="b-src" style={{ margin: 0, maxWidth: "640px" }}>{scopeNote(market)}</p>}
          </header>
          <KpiStrip tiles={[
            { v: inr(n), label: "registered projects matched", sub: `GujRERA address names ${loc.name}${date ? ` · ${date}` : ""}` },
            { v: inr(future), label: "list a future completion date", sub: n ? `${Math.round((future / n) * 100)}% of ${inr(n)} · a planned date, not delivery` : "a planned date, not delivery" },
            // this area's share of the district register (the area's story); register-wide coverage (matched / total) lives in the sources line
            { v: districtTotal && n ? (n / districtTotal < 0.01 ? "<1%" : `${Math.round((n / districtTotal) * 100)}%`) : "–", label: `of ${loc.city} district's registered projects`, sub: districtTotal ? `${inr(n)} of ${inr(districtTotal)} · GujRERA address names ${loc.name} · projects, not units` : "district total not available" },
          ]} />
          <SectionNav items={nav} />

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "20px" }}>
            <ReportBlock id="activity" title="Project activity" takeaway={pk.key ? `Most matched projects declared a ${pk.key} start (${pk.v} of ${inr(n)}).` : undefined}
              basis={{ kind: "projects", matched: sum(start), total: n, measure: "by declared start year (this area's matched projects)", date }}
              table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Start year</th><th style={head}>Projects</th></tr></thead><tbody>{start.map((r) => <tr key={r.key}><td style={cell}>{r.key}</td><td style={cell}>{r.v}</td></tr>)}</tbody></table>}>
              <Columns rows={start} label={`${loc.name}: projects by declared start year`} />
            </ReportBlock>
            <ReportBlock id="pipeline" title="Declared completion pipeline" takeaway={n ? `${inr(future)} of ${inr(n)} list a completion date of ${thisYear} or later: a planned date, not delivery.` : undefined}
              basis={{ kind: "projects", matched: sum(done), total: n, measure: "by declared completion year; amber = this year or later", date }}
              table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Completion year</th><th style={head}>Projects</th></tr></thead><tbody>{done.map((r) => <tr key={r.key}><td style={cell}>{r.key}</td><td style={cell}>{r.v}</td></tr>)}</tbody></table>}>
              <Columns rows={done} label={`${loc.name}: projects by declared completion year`} accentFrom={thisYear} />
            </ReportBlock>
          </div>

          {loc.types.length > 0 && (
            <ReportBlock id="types" title="What is being built" takeaway={bestType ? `${String(bestType.key)} is the most common declared type (${bestType.projects} of ${inr(n)}).` : undefined}
              basis={{ kind: "projects", matched: sum(loc.types.map((t) => ({ v: t.projects }))), total: n, measure: "by declared project type", date }}>
              <BarsList label={`${loc.name}: projects by declared type`} rows={loc.types.map((t) => ({ key: String(t.key), label: String(t.key), v: t.projects }))} />
            </ReportBlock>
          )}

          <UnitSupplyBlock v={units} />
          <BhkTiles data={bhk} where={loc.name} />

          {series.length > 0 && (
            <section id="index" style={{ scrollMarginTop: "16px", display: "grid", gap: "10px" }} aria-labelledby="index-h">
              <H id="index-h">City index context</H>
              <p className="b-src" style={{ margin: 0 }}>City-level series for {loc.city}, kept apart and never blended. They describe the city, not {loc.name}.</p>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "20px" }}>
                {series.map(([title, pts, source]) => (
                  <ReportBlock key={title} title={title} takeaway="A direction for the city, not rupees per sq ft and not this area."
                    basis={{ kind: "index", source, period: fmtPeriod(pts[pts.length - 1].period, pts[pts.length - 1].provisional), coverage: `city level, ${Math.min(pts.length, 16)} points` }}>
                    <IndexLine title={title} pts={pts} />
                  </ReportBlock>
                ))}
              </div>
            </section>
          )}

          <div style={{ scrollMarginTop: "16px" }}>{areaCard}</div>

          <ReportBlock id="projects" title={`Projects in ${loc.name}`} takeaway="Newest start first. Declared unit-price bounds are promoter declarations in the register (verify there), not asking prices."
            basis={{ kind: "projects", matched: loc.new_projects.length, total: n, measure: "newest listed", date }}>
            {loc.new_projects.length === 0 ? <p className="b-src" style={{ margin: 0 }}>No projects are matched to this area in the export.</p> : (
              <>
                <div className="ptable" style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label="Project details (scrolls sideways on a small screen)">
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px", minWidth: "420px" }}>
                    <thead><tr>{["Project", "Type", "Start", "Completion"].map((h) => <th key={h} style={head}>{h}</th>)}</tr></thead>
                    <tbody>{loc.new_projects.map((q) => (
                      <tr key={q.entity_id}>
                        <td style={cell}><Link href={`/projects/${q.entity_id}`} style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>{q.name}</Link></td>
                        <td style={cell}>{q.ptype ?? "not stated"}</td><td style={cell}>{dmy(q.start_date)}</td><td style={cell}>{dmy(q.completion_date)}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
                <ProjectCards total={n} projects={loc.new_projects.map((q) => ({ id: q.entity_id, name: q.name, ptype: q.ptype, start: q.start_date, done: q.completion_date, declared: { min: q.declared_unit_price.declared_unit_price_min, max: q.declared_unit_price.declared_unit_price_max, swapped: q.declared_unit_price.bounds_swapped } }))} />
              </>
            )}
          </ReportBlock>

          {rates ? <AreaRatePanel area={loc.name} city={loc.city} data={rates} /> : null}

          {top.length > 0 && (
            <ReportBlock id="neighbours" title={`Largest areas in ${loc.city}`} takeaway={`${top[0].name} has the most matched projects (${inr(top[0].supply.projects.value ?? 0)}).`}
              basis={{ kind: "projects", matched: matchedAll, total: districtTotal, measure: "matched to a named area, top 8 shown", date }}>
              <BarsList label={`Largest areas in ${loc.city}`} rows={top.map((l) => ({ key: l.slug, label: l.name, v: l.supply.projects.value ?? 0, href: `/${state}/${city}/${l.slug}`, hi: l.slug === loc.slug }))} />
              <p className="b-src" style={{ margin: 0 }}><Link href={`/${state}/${city}`} style={{ color: "inherit", textDecoration: "underline" }}>Every {loc.city} area</Link></p>
            </ReportBlock>
          )}

          <SourcesDetails lines={[
            <>Projects: {stateName === "Gujarat" ? "Gujarat RERA (GujRERA)" : `${stateName} RERA`} register export{date ? ` of ${date}` : ""}. A project is matched to {loc.name} when its register address names {loc.name} and no other area. Counts are projects, not units, listings, demand or prices.</>,
            <>{market ? scopeNote(market) : ""} Positions on the map are checked place points, never area boundaries.</>,
            <>Coverage: {inr(matchedAll)} of {districtTotal ? inr(districtTotal) : "the"} {loc.city}-district register projects are matched to a named area; the rest are on the city page or have no area in their address. No asking range is published for this area yet.</>,
            <>City index: RBI house price index (registered transactions) and NHB RESIDEX (lender valuations) are different measures, both city level, and say nothing about a single area.{missing ? ` No ${missing} series is published for ${loc.city} yet.` : ""}</>,
            <>Declared completion dates are developers&apos; planned dates in the register, not delivery.</>,
          ]} />
        </div>
      </div>
    </>
  );
}
