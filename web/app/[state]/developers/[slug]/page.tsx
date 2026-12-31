import type { Metadata } from "next";
import { notFound } from "next/navigation";
import Breadcrumbs from "@/components/Breadcrumbs";
import BoardHeader from "@/components/report/BoardHeader";
import DeveloperProfile from "@/components/atlas/developer/DeveloperProfile";
import { getCityLocalities, getDeveloperResearch } from "@/lib/api";
import { districtSlug } from "@/lib/city-district";
import { FACTS_AS_OF, getDeveloper, registry, totalsOf } from "@/lib/developer-profile";
import { breadcrumbLd, ldScript, robotsMeta, type Crumb } from "@/lib/seo";

type Params = { state: string; slug: string };
const find = (p: Params) => (p.state === "gujarat" ? getDeveloper(p.slug) : null);

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const p = await params, d = find(p);
  if (!d) return { robots: { index: false, follow: false } };
  const t = totalsOf(d);
  const description = `${d.name}, ${d.district}: ${d.projects.length} GujRERA-registered ${d.projects.length === 1 ? "project" : "projects"}${t.units ? `, ${t.units.toLocaleString("en-IN")} declared units` : ""}, projects on a timeline, booking and declared build time against Gujarat. Sourced from the register, dated.`;
  return {
    title: `${d.name}: projects, units and build record`,
    description,
    alternates: { canonical: `/gujarat/developers/${d.slug}` },
    robots: robotsMeta({ index: d.indexable, follow: true }),
    openGraph: { title: `${d.name}, developer profile`, description, url: `/gujarat/developers/${d.slug}`, siteName: "Growth Atlas", type: "website", locale: "en_IN" },
  };
}

export default async function DeveloperPage({ params }: { params: Promise<Params> }) {
  const p = await params, d = find(p);
  if (!d) notFound();
  // Area links only where the area page exists: the builder's district names a city (Ahmedabad, Surat, ...) whose published areas we read.
  const city = districtSlug(d.district);
  const areas = new Set((await getCityLocalities(city).catch(() => null))?.localities.map((l) => l.slug) ?? []);
  const areaHref = (a: string) => (areas.has(a) ? `/gujarat/${city}/${a}` : null);
  const research = await getDeveloperResearch(d.id, d.district).catch(() => null); // empty parts when nothing was delivered; an API outage shows the honest empty state
  const crumbs: Crumb[] = [{ name: "India", path: "/" }, { name: "Gujarat", path: "/gujarat" }, { name: "Developers", path: "/gujarat/developers" }, { name: d.name, path: `/gujarat/developers/${d.slug}` }];
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(breadcrumbLd(crumbs)) }} />
      <div className="tpl-board tpl-city">
        <BoardHeader />
        <div className="b-w" style={{ display: "grid", gap: "12px", padding: "16px 24px 48px" }}>
          <Breadcrumbs crumbs={crumbs} />
          <DeveloperProfile dev={d} market={registry().market} areaHref={areaHref} asOf={FACTS_AS_OF} research={research} />
        </div>
      </div>
    </>
  );
}
