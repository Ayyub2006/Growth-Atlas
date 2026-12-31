import type { Metadata } from "next";
import MainView from "@/components/tpl/MainView";
import IndiaChoropleth from "@/components/atlas/IndiaChoropleth";
import IndiaMapSwitch from "@/components/atlas/IndiaMapSwitch";
import ReraTopList, { ReraStateChoropleth } from "@/components/atlas/ReraStateMap";
import IndiaIndexCards from "@/components/atlas/IndiaIndexCards";
import { indiaCardsData } from "@/lib/boards/india-cards-data";
import { mainData } from "@/lib/boards/main";
import { INDEX, ldScript, robotsMeta, websiteLd } from "@/lib/seo";

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: { absolute: "Growth Atlas | India housing market in honest ranges" },
    description: "India's housing market, state to city to area: RBI and NHB price-index direction and Gujarat asking-price ranges to buy and rent, each with its sample size and date.",
    alternates: { canonical: "/" },
    robots: robotsMeta(INDEX),
  };
}

/** India (main page): Nash's reference board "1 · India (main page)", values live from the API. */
export default async function HomePage() {
  const [d, cards] = await Promise.all([mainData(), indiaCardsData()]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(websiteLd()) }} />
      <MainView d={d} extra={<IndiaIndexCards d={{ ...cards, gujProjects: d.gujRera?.projects, gujAsOf: d.gujRera?.asOf }} />} mapCard={<IndiaMapSwitch rera={<><ReraStateChoropleth /><ReraTopList /></>} coverage={<IndiaChoropleth rows={d.indexMap.rows} rbiPeriod={d.indexMap.rbiPeriod} nhbPeriod={d.indexMap.nhbPeriod} />} />} />
    </>
  );
}
