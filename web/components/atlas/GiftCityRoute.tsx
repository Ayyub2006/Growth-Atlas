/* GIFT City as its OWN page composition (Third Eye architecture review, Nash "no band-aids"): its own hero, in-page nav
   and data sections, sharing only the site chrome, breadcrumbs and SEO helpers. Card styles come from the city template
   scope (.tpl-city .b-*); no generic price board is rendered and then hidden. */
import Breadcrumbs from "@/components/Breadcrumbs";
import BoardHeader from "@/components/report/BoardHeader";
import GiftCityPage from "@/components/atlas/GiftCityPage";
import MarketRatesGroup from "@/components/atlas/MarketRatesGroup";
import CityContextGroup from "@/components/atlas/CityContextGroup";
import { getCityContext, getCityMarketRates } from "@/lib/api";
import { breadcrumbLd, ldScript, placeLd, type Crumb } from "@/lib/seo";

const NAV: [string, string][] = [["#zones-market", "Zones and prices"], ["#projects", "Projects"], ["#context", "Buyer context"]];

export default async function GiftCityRoute({ state }: { state: string }) {
  const context = await getCityContext(state, "gift-city").catch(() => null);
  const rates = await getCityMarketRates(state, "gift-city").catch(() => null); // anonymous asking-rate benchmarks (404 until published)
  const crumbs: Crumb[] = [{ name: "India", path: "/" }, { name: "Gujarat", path: `/${state}` }, { name: "GIFT City", path: `/${state}/gift-city` }];
  return (
    <>
      {[placeLd("GIFT City", crumbs[2].path, "City", crumbs[1]), breadcrumbLd(crumbs)].map((ld, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(ld) }} />)}
      <div className="tpl-board tpl-city tpl-gift-page" data-gift-route="">
        <BoardHeader />
        <div className="b-w" style={{ display: "grid", gap: "20px", padding: "16px 24px 48px" }}>
          <Breadcrumbs crumbs={crumbs} />
          <header style={{ display: "grid", gap: "8px" }}>
            <span className="b-e" style={{ color: "var(--k-text-FFC857)", fontSize: "13px", fontWeight: 700, letterSpacing: ".04em" }}>GIFT City market overview</span>
            <h1 className="b-h" style={{ fontSize: "clamp(34px, 6vw, 56px)", fontWeight: 700, lineHeight: 1.05 }}>GIFT City</h1>
            <p style={{ margin: 0, fontSize: "16px", lineHeight: 1.5, maxWidth: "640px" }}>Gujarat International Finance Tec-City, Gandhinagar district: registered projects by zone, two sources&apos; asking rates, the planned zone footprint and the costs a buyer should check. Every figure names its source and date.</p>
          </header>
          <nav aria-label="On this page" style={{ display: "flex", flexWrap: "wrap", gap: "4px 18px" }}>
            {NAV.map(([href, label]) => <a key={href} href={href} style={{ display: "inline-flex", alignItems: "center", minHeight: "44px", fontWeight: 600, textDecoration: "underline" }}>{label}</a>)}
          </nav>
          <GiftCityPage />
          {rates ? <MarketRatesGroup name="GIFT City" data={rates} /> : null}
          {context ? <CityContextGroup name="GIFT City" stateName="Gujarat" context={context} /> : null}
        </div>
      </div>
    </>
  );
}
