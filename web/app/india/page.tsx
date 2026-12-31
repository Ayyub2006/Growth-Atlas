import { ArrowRight, Building2, FileCheck2, Landmark, Scale } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import IndiaChoropleth from "@/components/atlas/IndiaChoropleth";
import IndiaIndexCards from "@/components/atlas/IndiaIndexCards";
import IndiaMapSwitch from "@/components/atlas/IndiaMapSwitch";
import ReraTopList, { ReraStateChoropleth } from "@/components/atlas/ReraStateMap";
import {
  ComparisonTable,
  EmptyState,
  LastUpdatedLabel,
  PageContainer,
  SectionHeader,
  SourceBadge,
  StatisticCard,
  type ComparisonColumn,
} from "@/components/ui";
import { getSummary } from "@/lib/api";
import { indiaCardsData } from "@/lib/boards/india-cards-data";
import { mainData } from "@/lib/boards/main";
import rbiCreditData from "@/lib/data/rbi-housing-credit.json";
import reraNationalData from "@/lib/data/mohua-rera-national.json";
import reraStatesData from "@/lib/data/rera-states-2025-03-17.json";
import { dmy, fmtPeriod, inr, lakhCrore, pct, slugify } from "@/lib/format";
import { breadcrumbLd, ldScript, placeLd, placeRobots, robotsMeta } from "@/lib/seo";

type ReraStateRow = { projects: number; agents: number } | null;

type StateTableRow = {
  id: string;
  name: string;
  href: string;
  coverageLabel: string;
  coverageTone: "official" | "registered" | "neutral";
  indexCount: number;
  reraProjects: string;
  reraAgents: string;
  reraMissing: boolean;
  sourcePeriod: string;
};

export async function generateMetadata(): Promise<Metadata> {
  const summary = await getSummary().catch(() => null);
  const ok = Boolean(summary?.all_india_index?.length);
  return {
    title: { absolute: "India housing market overview | Growth Atlas" },
    description:
      "National housing market indicators for India: RBI House Price Index, NHB RESIDEX, MoHUA RERA registrations by state, bank housing credit, and macro trends with sources and dates.",
    alternates: { canonical: "/india" },
    robots: robotsMeta(placeRobots(ok)),
  };
}

export default async function IndiaOverviewPage() {
  const [d, cards, summary] = await Promise.all([
    mainData(),
    indiaCardsData(),
    getSummary().catch(() => null),
  ]);

  const national = summary?.all_india_index.find((i) => i.measure === "rbi_hpi") ?? null;
  const reraNat = reraNationalData as { projects: number; agents: number; read: string };
  const credit = rbiCreditData as { outstanding: number; yoyReported: number; asOf: string; published: string; prevDate: string };
  const reraStates = reraStatesData.states as Record<string, ReraStateRow>;

  const rbiLast = "last" in d.rbi ? d.rbi.last : null;
  const rbiHits = "hits" in d.rbi ? d.rbi.hits : [];
  const covByState = new Map(d.states.map((s) => [s.name, s]));
  const idxByState = new Map(d.indexMap.rows.map((r) => [r.name, r]));

  const crumbs = [
    { name: "India", path: "/" },
    { name: "India overview", path: "/india" },
  ];
  const lds = [placeLd("India", "/india", "Country"), breadcrumbLd(crumbs)];

  // Build fair, single-source comparison table across all 36 states & UTs
  const tableRows: StateTableRow[] = Object.entries(reraStates)
    .sort(([a, x], [b, y]) => (y?.projects ?? -1) - (x?.projects ?? -1) || a.localeCompare(b))
    .map(([name, val]) => {
      const cov = covByState.get(name);
      const idx = idxByState.get(name);
      const isZero = val !== null && val.projects === 0 && val.agents === 0;
      const isMissing = val === null;
      return {
        id: slugify(name),
        name,
        href: `/${slugify(name)}`,
        coverageLabel: cov?.kind === "g" ? "Deep data" : cov?.kind === "i" ? "Index only" : "No data yet",
        coverageTone: cov?.kind === "g" ? "official" : cov?.kind === "i" ? "registered" : "neutral",
        indexCount: idx?.n ?? 0,
        reraProjects: isMissing ? "Not reported" : isZero ? "0 reported" : inr(val.projects),
        reraAgents: isMissing ? "Not reported" : isZero ? "0 reported" : inr(val.agents),
        reraMissing: isMissing,
        sourcePeriod: "17 Mar 2025 · MoHUA (LS Q3299)",
      };
    });

  const columns: ComparisonColumn<StateTableRow>[] = [
    {
      key: "state",
      header: "State / UT",
      render: (r) => (
        <Link href={r.href} className="ga-table-link">
          {r.name}
        </Link>
      ),
    },
    {
      key: "coverage",
      header: "Atlas Coverage",
      render: (r) => <SourceBadge label={r.coverageLabel} tone={r.coverageTone} />,
    },
    {
      key: "indexCount",
      header: "Index Markets",
      align: "right",
      render: (r) => (r.indexCount > 0 ? inr(r.indexCount) : <span className="ga-muted-cell">None</span>),
    },
    {
      key: "projects",
      header: "RERA Projects",
      align: "right",
      render: (r) => (r.reraMissing ? <span className="ga-muted-cell">{r.reraProjects}</span> : r.reraProjects),
    },
    {
      key: "agents",
      header: "RERA Agents",
      align: "right",
      render: (r) => (r.reraMissing ? <span className="ga-muted-cell">{r.reraAgents}</span> : r.reraAgents),
    },
    {
      key: "source",
      header: "Reporting Period & Source",
      render: (r) => r.sourcePeriod,
    },
  ];

  const latestPeriodLabel = d.indexMap.rbiPeriod ?? dmy(reraNat.read);

  return (
    <div className="ga-page">
      {lds.map((ld, i) => (
        <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />
      ))}

      {/* 1. Page Introduction */}
      <section className="ga-india-intro" aria-labelledby="india-title">
        <PageContainer size="wide">
          <Breadcrumbs crumbs={crumbs} />
          <div className="ga-india-head">
            <div>
              <p className="ga-eyebrow">National overview</p>
              <h1 id="india-title" className="ga-india-title">
                India housing market overview
              </h1>
              <p className="ga-india-lead">
                National price indices, state-level RERA registrations, bank housing credit, and inflation context across
                all {d.nStates} states and union territories. Asking prices, registered-transaction indices, and lender
                valuations are always reported separately.
              </p>
            </div>
            <div className="ga-india-meta">
              <SourceBadge label="Official & Registered Data" tone="official" />
              <LastUpdatedLabel date={latestPeriodLabel} prefix="Latest index" />
            </div>
          </div>

          <nav className="ga-page-jump" aria-label="On this page">
            <a href="#indicators">National indicators</a>
            <a href="#states">State exploration</a>
            <a href="#trends">Price index trends</a>
            <a href="#context">Macro &amp; finance context</a>
            <a href="#regulatory">Regulatory &amp; finance links</a>
            <a href="#state-table">State comparison table</a>
          </nav>
        </PageContainer>
      </section>

      {/* 2. National Housing Indicators */}
      <section id="indicators" className="ga-band-tight ga-band-surface" aria-labelledby="india-kpi-h">
        <PageContainer size="wide">
          <SectionHeader
            id="india-kpi-h"
            eyebrow="National indicators"
            title="Key verified measures"
            description="Each card reports one measure, its unit, source, and reporting period. No incompatible metrics are blended."
          />
          <div className="ga-kpi-grid ga-kpi-grid-5">
            <StatisticCard
              label="All-India RBI HPI (level)"
              value={rbiLast ? rbiLast.value.toFixed(1) : "Unavailable"}
              sub={rbiLast ? `Registered transactions · base ${rbiLast.base}` : "Series unavailable"}
              sourceLabel={rbiLast?.provisional ? "Provisional" : "RBI HPI"}
              sourceTone={rbiLast?.provisional ? "indicative" : "official"}
              tone={rbiLast?.provisional ? "amber" : "forest"}
              asOf={rbiLast?.period ?? undefined}
            />
            <StatisticCard
              label="All-India RBI HPI (YoY)"
              value={national?.yoy_pct != null ? pct(national.yoy_pct) : "Unavailable"}
              sub={national ? "Published by RBI (all-India headline)" : "YoY change unavailable"}
              sourceLabel="RBI Published"
              sourceTone="official"
              asOf={national ? fmtPeriod(national.period, national.provisional) : undefined}
            />
            <StatisticCard
              label="Bank housing loans"
              value={`₹${lakhCrore(credit.outstanding)}L cr`}
              sub={`+${credit.yoyReported}% YoY reported · provisional, select banks (~95% non-food credit)`}
              sourceLabel="RBI Table 15"
              sourceTone="official"
              asOf={dmy(credit.asOf)}
            />
            <StatisticCard
              label="RERA registered projects"
              value={inr(reraNat.projects)}
              sub={`${inr(reraNat.agents)} agents registered (not homes for sale)`}
              sourceLabel="MoHUA"
              sourceTone="registered"
              tone="sage"
              asOf={dmy(reraNat.read)}
            />
            <StatisticCard
              label="Index-covered cities"
              value={d.kIdx}
              sub={`${d.venn.rbi} RBI HPI · ${d.venn.nhb} NHB RESIDEX across ${d.venn.states} states/UTs`}
              sourceLabel="Coverage"
              sourceTone="neutral"
            />
          </div>
        </PageContainer>
      </section>

      {/* 3. State-level Exploration */}
      <section id="states" className="ga-band" aria-labelledby="india-states-h">
        <PageContainer size="wide">
          <SectionHeader
            id="india-states-h"
            eyebrow="State-level exploration"
            title="Explore by state and union territory"
            description="Switch between the dated RERA registration snapshot (17 Mar 2025) and published price-index market coverage. Select any state on the map or ranking to open its page."
          />
          <div className="ga-map-wrap">
            <IndiaMapSwitch
              rera={
                <>
                  <ReraStateChoropleth />
                  <ReraTopList />
                </>
              }
              coverage={
                <IndiaChoropleth
                  rows={d.indexMap.rows}
                  rbiPeriod={d.indexMap.rbiPeriod}
                  nhbPeriod={d.indexMap.nhbPeriod}
                />
              }
            />
          </div>
        </PageContainer>
      </section>

      {/* 4. National Trends & Macro Context */}
      <section className="ga-band ga-band-sage" aria-labelledby="india-hpi-h">
        <PageContainer size="wide">
          <SectionHeader
            id="india-hpi-h"
            eyebrow="National trends"
            title="All-India house price index over time"
            description="Quarterly registered-transaction index published by the Reserve Bank of India. Shows price direction, not rupees per square foot."
            meta={<SourceBadge label="RBI DBIE" tone="official" />}
          />

          <div className="ga-hpi-chart">
            <div className="ga-hpi-head">
              <div>
                <h3 className="b-h" style={{ fontSize: "1.15rem" }}>
                  RBI house price index · All India
                </h3>
                <p className="b-src">{d.rbi.sub}</p>
              </div>
              {rbiLast?.provisional ? <SourceBadge label="Latest quarter provisional" tone="indicative" /> : null}
            </div>

            {rbiLast ? (
              <>
                <svg
                  viewBox="0 0 400 130"
                  preserveAspectRatio="none"
                  style={{ width: "100%", height: "200px", display: "block" }}
                  role="img"
                  aria-label={d.rbi.aria}
                >
                  <path d="M0 32h400M0 65h400M0 98h400" style={{ stroke: "var(--k-stroke-1E3149)" }} strokeWidth="1" />
                  <path d={d.rbi.area} style={{ fill: "var(--k-fill-1D1F5E)" }} />
                  <polyline
                    points={d.rbi.line}
                    fill="none"
                    style={{ stroke: "var(--k-stroke-9A9DFF)" }}
                    strokeWidth="2.5"
                    vectorEffect="non-scaling-stroke"
                  />
                  <path
                    d={d.rbi.prov}
                    style={{ stroke: "var(--k-stroke-9A9DFF)" }}
                    strokeWidth="2.5"
                    strokeDasharray="5 4"
                    vectorEffect="non-scaling-stroke"
                  />
                  {rbiHits.map((h, i) => (
                    <rect
                      key={i}
                      x={h.x - 200 / Math.max(1, rbiHits.length - 1)}
                      y="0"
                      width={400 / Math.max(1, rbiHits.length - 1)}
                      height="130"
                      fill="transparent"
                      tabIndex={0}
                      data-tip={h.tip}
                    />
                  ))}
                </svg>
                <div className="ga-hpi-axis">
                  <span>{d.rbi.x0}</span>
                  <span>{d.rbi.x1}</span>
                  <span className="ga-hpi-axis-end">{d.rbi.x2}</span>
                </div>
                <p className="b-src">{d.rbi.note}</p>
              </>
            ) : (
              <EmptyState
                title="National index series unavailable"
                description="The quarterly RBI House Price Index could not be loaded right now."
              />
            )}
          </div>

          <IndiaIndexCards d={{ ...cards, gujProjects: d.gujRera?.projects, gujAsOf: d.gujRera?.asOf }} />
        </PageContainer>
      </section>

      {/* 5. Regulatory & Finance Context */}
      <section id="regulatory" className="ga-band" aria-labelledby="india-reg-h">
        <PageContainer size="wide">
          <SectionHeader
            id="india-reg-h"
            eyebrow="Regulatory & finance context"
            title="Key reference frameworks"
            description="Jump directly to regulatory registers, official housing price indices, and macroeconomic housing-finance releases."
          />
          <div className="ga-context-grid">
            <Link href="/gujarat" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><FileCheck2 size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">RERA Information</h3>
              <p className="ga-tool-desc">
                MoHUA tracks {inr(reraNat.projects)} projects nationally (read {dmy(reraNat.read)}). Deep register-level
                project exports are currently live for Gujarat ({d.kProj} projects, as of {d.guj.asOf}).
              </p>
              <span className="ga-tool-link">Open Gujarat register data <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <a href="#trends" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><Building2 size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">NHB RESIDEX</h3>
              <p className="ga-tool-desc">
                National Housing Bank lender-valuation index covering {d.venn.nhb} cities as a four-quarter moving
                average. Reported separately from RBI registered transactions.
              </p>
              <span className="ga-tool-link">Compare NHB city rankings <ArrowRight size={14} aria-hidden="true" /></span>
            </a>
            <a href="#india-hpi-h" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><Scale size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">RBI Housing Price Index</h3>
              <p className="ga-tool-desc">
                Registered-transaction price index across {d.venn.rbi} cities and All India (base {cards.base} = 100).
                Latest quarter is marked provisional until revised.
              </p>
              <span className="ga-tool-link">View RBI index trend <ArrowRight size={14} aria-hidden="true" /></span>
            </a>
            <Link href="/housing-finance" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><Landmark size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">Housing Finance &amp; Macro</h3>
              <p className="ga-tool-desc">
                Explore repo and lending rates, bank credit vs HFCs, state-wise loan disbursements, inflation, GDP, and
                stamp-duty revenue.
              </p>
              <span className="ga-tool-link">Open Housing Finance <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
          </div>
        </PageContainer>
      </section>

      {/* 6. State Comparison Table */}
      <section id="state-table" className="ga-band ga-band-surface" aria-labelledby="india-table-h">
        <PageContainer size="wide">
          <SectionHeader
            id="india-table-h"
            eyebrow="State comparison"
            title="All 36 states and union territories compared"
            description="Single-source RERA registrations snapshot (17 Mar 2025) alongside GrowthAtlas coverage status and published index market counts. Missing values are marked Not reported rather than zero."
          />
          <ComparisonTable
            ariaLabel="Comparison of Indian states and union territories by Atlas coverage, index markets, and RERA registrations"
            columns={columns}
            rows={tableRows}
            sourceNote={
              <>
                RERA registrations: MoHUA &ldquo;RERA Implementation Progress Report&rdquo; as on 17 Mar 2025, annexed to
                Lok Sabha Unstarred Question 3299 (India total then: {inr(reraStatesData.totals.projects)} projects,{" "}
                {inr(reraStatesData.totals.agents)} agents). Index markets count geographies in RBI HPI or NHB RESIDEX
                (separate dates and methodologies; not prices). See <Link href="/data-credits">Data credits</Link>.
              </>
            }
          />
        </PageContainer>
      </section>
    </div>
  );
}
