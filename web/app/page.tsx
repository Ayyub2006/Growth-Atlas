import { ArrowRight, BookOpen, Calculator, Landmark, LineChart, MapPinned } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import SearchBox from "@/components/SearchBox";
import IndiaChoropleth from "@/components/atlas/IndiaChoropleth";
import IndiaMapSwitch from "@/components/atlas/IndiaMapSwitch";
import ReraTopList, { ReraStateChoropleth } from "@/components/atlas/ReraStateMap";
import { LastUpdatedLabel, PageContainer, SectionHeader, SourceBadge, StatisticCard, EmptyState } from "@/components/ui";
import { mainData } from "@/lib/boards/main";
import { dmy, inr } from "@/lib/format";
import { INDEX, ldScript, robotsMeta, websiteLd } from "@/lib/seo";
import reraNational from "@/lib/data/mohua-rera-national.json";

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: { absolute: "Growth Atlas | Understand India's housing markets" },
    description:
      "Indian housing market intelligence: RBI and NHB price indices, RERA registrations, housing finance context, and dated asking-price ranges with transparent methodology.",
    alternates: { canonical: "/" },
    robots: robotsMeta(INDEX),
  };
}

export default async function HomePage() {
  const d = await mainData();
  const rera = reraNational as { projects: number; agents: number; read: string };
  const deepStates = d.states.filter((s) => s.kind === "g");
  const indexStates = d.states.filter((s) => s.kind === "i");
  const noneStates = d.states.filter((s) => s.kind === "n");
  const orderedStates = [...deepStates, ...indexStates, ...noneStates];

  const rbiLast = "last" in d.rbi ? d.rbi.last : null;
  const rbiValue = rbiLast ? rbiLast.value.toFixed(1) : "Unavailable";
  const rbiPeriod = rbiLast ? `${rbiLast.period}${rbiLast.provisional ? " · provisional" : ""}` : null;

  return (
    <div className="ga-page">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(websiteLd()) }} />

      {/* 1. Hero Section */}
      <section className="ga-hero" aria-labelledby="home-hero-title">
        <PageContainer size="wide">
          <div className="ga-hero-grid">
            <div className="ga-hero-copy">
              <p className="ga-eyebrow">Indian housing market intelligence</p>
              <h1 id="home-hero-title" className="ga-hero-title">
                Understand India&apos;s Housing Markets.
              </h1>
              <p className="ga-hero-lead">
                Explore housing prices, market indicators, housing finance, and regulatory information through
                structured data and transparent methodology.
              </p>
              <div className="ga-hero-actions">
                <Link href="/india" className="btn">
                  Explore India <ArrowRight size={16} strokeWidth={2} aria-hidden="true" />
                </Link>
                <a href="#markets" className="btn ghost">
                  Explore Markets
                </a>
              </div>
              <div className="ga-hero-search">
                <SearchBox inputId="home-search" placeholder="Search a state, city, or locality" />
              </div>
            </div>

            <aside className="ga-hero-panel" aria-label="National index coverage summary">
              <div className="ga-hero-panel-head">
                <div>
                  <p className="ga-eyebrow">Index coverage</p>
                  <h2 className="ga-hero-panel-title">Published city price indices</h2>
                </div>
                <SourceBadge label="Official" tone="official" />
              </div>

              {d.venn.all > 0 ? (
                <>
                  <div className="ga-cov-bar" role="img" aria-label={d.venn.aria}>
                    <span className="ga-cov-rbi" style={{ flex: Math.max(1, d.venn.r) }} title={`${d.venn.r} cities in RBI HPI only`}>
                      {d.venn.r}
                    </span>
                    <span className="ga-cov-both" style={{ flex: Math.max(1, d.venn.b) }} title={`${d.venn.b} cities in both indices`}>
                      {d.venn.b} both
                    </span>
                    <span className="ga-cov-nhb" style={{ flex: Math.max(1, d.venn.n) }} title={`${d.venn.n} cities in NHB RESIDEX only`}>
                      {d.venn.n}
                    </span>
                  </div>
                  <ul className="ga-cov-legend">
                    <li>
                      <span>RBI HPI (registered transactions)</span>
                      <strong>{d.venn.rbi} cities</strong>
                    </li>
                    <li>
                      <span>NHB RESIDEX (lender valuations)</span>
                      <strong>{d.venn.nhb} cities</strong>
                    </li>
                    <li>
                      <span>Distinct cities across {d.venn.states} states &amp; UTs</span>
                      <strong>{d.venn.all} cities</strong>
                    </li>
                  </ul>
                </>
              ) : (
                <EmptyState
                  title="Index coverage unavailable"
                  description="National index counts could not be loaded right now. Use the links below to browse covered markets."
                />
              )}

              <div>
                <p className="ga-eyebrow" style={{ marginBottom: 8 }}>Active deep-data markets</p>
                <div className="ga-hub-strip">
                  <Link href="/gujarat" className="ga-hub-pill">Gujarat</Link>
                  {d.guj.areaCities.map((c) => (
                    <Link key={c.href} href={c.href} className="ga-hub-pill">
                      {c.name} · {c.n} areas
                    </Link>
                  ))}
                  <Link href="/gujarat/gift-city" className="ga-hub-pill">GIFT City</Link>
                </div>
              </div>
            </aside>
          </div>
        </PageContainer>
      </section>

      {/* 2. Key National Indicators */}
      <section className="ga-band-tight ga-band-surface" aria-labelledby="home-indicators-h">
        <PageContainer size="wide">
          <SectionHeader
            id="home-indicators-h"
            eyebrow="Key indicators"
            title="Verified national snapshot"
            description="Every figure names its dataset and reporting period. Asking prices, registered indices, and regulatory counts are kept separate."
            action={
              <Link href="/india" className="btn ghost">
                Full India overview
              </Link>
            }
          />
          <div className="ga-kpi-grid">
            <StatisticCard
              label="States & UTs with data"
              value={`${d.kStates} of ${d.nStates}`}
              sub={`${d.nDeep} with area-level depth, ${d.nIndexMore} with city indices`}
              sourceLabel="Coverage"
              sourceTone="neutral"
              tone="forest"
            />
            <StatisticCard
              label="Cities with a price index"
              value={d.kIdx}
              sub={`${d.venn.rbi} RBI registered · ${d.venn.nhb} NHB lender valuation`}
              sourceLabel="Official"
              sourceTone="official"
              asOf={d.indexMap.rbiPeriod ?? undefined}
            />
            <StatisticCard
              label="All-India RBI HPI"
              value={rbiValue}
              sub={rbiLast ? `Registered transactions, base ${rbiLast.base}${rbiLast.provisional ? " (provisional)" : ""}` : "Index series currently unavailable"}
              sourceLabel={rbiLast?.provisional ? "Provisional" : "RBI HPI"}
              sourceTone={rbiLast?.provisional ? "indicative" : "official"}
              tone={rbiLast?.provisional ? "amber" : "default"}
              asOf={rbiPeriod ?? undefined}
            />
            <StatisticCard
              label="Registered projects (national)"
              value={inr(rera.projects)}
              sub={`${inr(rera.agents)} agents registered under RERA (not homes for sale)`}
              sourceLabel="MoHUA"
              sourceTone="registered"
              tone="sage"
              asOf={dmy(rera.read)}
            />
          </div>
        </PageContainer>
      </section>

      {/* 3. Explore Markets (Hierarchy + Interactive Map + States Directory) */}
      <section id="markets" className="ga-band" aria-labelledby="home-markets-h">
        <PageContainer size="wide">
          <SectionHeader
            id="home-markets-h"
            eyebrow="Explore markets"
            title="Navigate from national trends to local detail"
            description="Start with India's macroeconomic and regulatory picture, then drill down into a state, city, or locality."
          />

          <div className="ga-hierarchy">
            <Link href="/india" className="ga-level-card">
              <span className="ga-level-step"><span>Level 1</span><MapPinned size={15} strokeWidth={1.8} aria-hidden="true" /></span>
              <h3 className="ga-level-title">India</h3>
              <p className="ga-level-desc">National indices, state RERA registrations, inflation context, and bank housing credit.</p>
              <span className="ga-level-cta">Open India overview <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <a href="#states" className="ga-level-card">
              <span className="ga-level-step"><span>Level 2</span><MapPinned size={15} strokeWidth={1.8} aria-hidden="true" /></span>
              <h3 className="ga-level-title">States &amp; UTs</h3>
              <p className="ga-level-desc">All {d.nStates} states and union territories, coverage notes, district maps, and city lists.</p>
              <span className="ga-level-cta">Browse states <ArrowRight size={14} aria-hidden="true" /></span>
            </a>
            <Link href="/gujarat#cities" className="ga-level-card">
              <span className="ga-level-step"><span>Level 3</span><MapPinned size={15} strokeWidth={1.8} aria-hidden="true" /></span>
              <h3 className="ga-level-title">Cities</h3>
              <p className="ga-level-desc">City price indices, asking-price distributions, project pipelines, and area comparisons.</p>
              <span className="ga-level-cta">Explore cities <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <Link href="/gujarat/ahmedabad#areas" className="ga-level-card">
              <span className="ga-level-step"><span>Level 4</span><MapPinned size={15} strokeWidth={1.8} aria-hidden="true" /></span>
              <h3 className="ga-level-title">Localities</h3>
              <p className="ga-level-desc">Dated asking-price ranges, GujRERA project timelines, nearby comparisons, and Budget Lens.</p>
              <span className="ga-level-cta">Browse areas <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
          </div>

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

          <div id="states" className="ga-dir-section">
            <SectionHeader
              eyebrow="Directory"
              title={`All ${d.nStates} states and union territories`}
              description="Every state opens a dedicated page. States without loaded data display a plain coverage note instead of estimates."
              level="h3"
            />
            <ul className="ga-states-grid">
              {orderedStates.map((s) => (
                <li key={s.name}>
                  <Link href={s.href} className="ga-state-link">
                    <span className="ga-state-name">
                      <span
                        className={`ga-dot ${s.kind === "g" ? "ga-dot-deep" : s.kind === "i" ? "ga-dot-index" : "ga-dot-none"}`}
                        aria-hidden="true"
                      />
                      <span>{s.name}</span>
                    </span>
                    <span className="ga-state-status">
                      {s.kind === "g" ? "Deep data" : s.kind === "i" ? "Index" : "No data"}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
            <div className="ga-dir-legend" aria-label="Coverage key">
              <span><i className="ga-dot ga-dot-deep" aria-hidden="true" /> Deep data ({d.nDeep})</span>
              <span><i className="ga-dot ga-dot-index" aria-hidden="true" /> Index data ({d.nIndexMore})</span>
              <span><i className="ga-dot ga-dot-none" aria-hidden="true" /> No data yet ({d.nNone})</span>
            </div>
          </div>
        </PageContainer>
      </section>

      {/* 4. Research & Tools */}
      <section className="ga-band ga-band-sage" aria-labelledby="home-tools-h">
        <PageContainer size="wide">
          <SectionHeader
            id="home-tools-h"
            eyebrow="Research & tools"
            title="Built for analysis, not property listings"
            description="Understand affordability, finance, market momentum, and the exact methodology behind every range."
          />
          <div className="ga-tools-grid">
            <Link href="/gujarat/ahmedabad/bopal#budget" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><Calculator size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">Budget Lens</h3>
              <p className="ga-tool-desc">See what size range a given budget corresponds to using dated asking-price bands across selected areas.</p>
              <span className="ga-tool-link">Open Budget Lens <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <Link href="/housing-finance" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><Landmark size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">Housing Finance</h3>
              <p className="ga-tool-desc">Track policy rates, bank housing loans, disbursements by state, inflation, GDP, and stamp-duty revenue.</p>
              <span className="ga-tool-link">Explore Housing Finance <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <Link href="/india#trends" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><LineChart size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">Market Indicators</h3>
              <p className="ga-tool-desc">Compare city-level RBI HPI and NHB RESIDEX momentum, where the two indices diverge, and inflation-adjusted trends.</p>
              <span className="ga-tool-link">View market indicators <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <Link href="/how-we-calculate" className="ga-tool-card">
              <span className="ga-tool-icon" aria-hidden="true"><BookOpen size={19} strokeWidth={1.8} /></span>
              <h3 className="ga-tool-title">Methodology &amp; Sources</h3>
              <p className="ga-tool-desc">Review how ranges are calculated, evidence tiers, area-basis separation, and every underlying data credit.</p>
              <span className="ga-tool-link">Read methodology <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
          </div>
        </PageContainer>
      </section>

      {/* 5. Data Transparency */}
      <section id="read" className="ga-band" aria-labelledby="home-transparency-h">
        <PageContainer size="wide">
          <div className="ga-transparency-grid">
            <div className="ga-transparency-copy">
              <p className="ga-eyebrow">Data transparency</p>
              <h2 id="home-transparency-h">Always a range. Never one invented price.</h2>
              <p>
                GrowthAtlas uses structured data from official indices, regulatory registers, and dated asking listings.
                Indicators differ by reporting period, geography, and methodology — so asking prices, registered
                transaction indices, and lender valuations are never blended onto one scale.
              </p>
              <div className="ga-inline-actions">
                <Link href="/how-we-calculate" className="btn ghost">How we calculate</Link>
                <Link href="/data-credits" className="btn ghost">Data credits</Link>
              </div>
              {d.guj.asOf ? <LastUpdatedLabel date={d.guj.asOf} prefix="GujRERA export as of" /> : null}
            </div>

            <div className="ga-range-card" aria-label="How to read a GrowthAtlas price range">
              <div className="ga-range-diagram" role="img" aria-label="Thin line shows full range widened 15 percent each side; thick bar shows the typical middle 80 percent band">
                <span className="ga-range-lbl-top">Typical band · middle 80%</span>
                <span className="ga-range-full" />
                <span className="ga-range-typical" />
                <span className="ga-range-lbl-lo">lowest − 15%</span>
                <span className="ga-range-lbl-hi">highest + 15%</span>
              </div>
              <div className="ga-range-rules">
                <div><strong>5 listings minimum.</strong> Smaller groups stay hidden rather than producing noisy estimates.</div>
                <div><strong>20+ listings</strong> earn a typical band ({d.nTypical} published Gujarat ranges).</div>
                <div><strong>Indicative</strong> marks single-source asking ranges.</div>
                <div><strong>Corroborated</strong> marks ranges backed by two or more sources.</div>
              </div>
            </div>
          </div>
        </PageContainer>
      </section>
    </div>
  );
}
