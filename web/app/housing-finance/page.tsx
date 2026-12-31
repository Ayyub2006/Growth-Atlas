import type { Metadata } from "next";
import Breadcrumbs from "@/components/Breadcrumbs";
import HousingFinance from "@/components/atlas/HousingFinance";
import { getMacro } from "@/lib/api";
import { INDEX, breadcrumbLd, ldScript, robotsMeta } from "@/lib/seo";

export const metadata: Metadata = {
  title: { absolute: "India housing finance and the economy | Growth Atlas" },
  description: "Interest rates, housing loans by lender, region and state, bank credit, inflation, GDP and state stamp-duty revenue: public statistical releases, each with its source and period.",
  alternates: { canonical: "/housing-finance" },
  robots: robotsMeta(INDEX),
};

export default async function HousingFinancePage() {
  const [macro, fiscal] = await Promise.all([getMacro().catch(() => null), getMacro("state_fiscal").catch(() => null)]);
  const crumbs = [{ name: "India", path: "/" }, { name: "Housing finance", path: "/housing-finance" }];
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(breadcrumbLd(crumbs)) }} />
      <Breadcrumbs crumbs={crumbs} />
      <h1>India housing finance and the economy</h1>
      <p className="sub">Interest rates, who lends for homes, where the loans go, prices and output, and what states raise from property. National and state figures from public releases, each with its source and period; none is a price for any property.</p>
      {macro ? <HousingFinance rows={macro.rows} fiscal={fiscal?.rows ?? []} /> : <p className="sub">These figures are being loaded and will appear here once published.</p>}
    </>
  );
}
