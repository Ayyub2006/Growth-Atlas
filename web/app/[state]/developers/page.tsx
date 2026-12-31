import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import Breadcrumbs from "@/components/Breadcrumbs";
import BoardHeader from "@/components/report/BoardHeader";
import { inr } from "@/lib/format";
import { listDevelopers, totalsOf } from "@/lib/developer-profile";
import { breadcrumbLd, ldScript, type Crumb } from "@/lib/seo";

export const metadata: Metadata = {
  title: "Gujarat developers and builders: projects, units and build record",
  description: "Every Gujarat builder with three or more GujRERA-registered projects: projects, declared units, areas, and a profile for each. Sourced from the register, dated.",
  alternates: { canonical: "/gujarat/developers" },
};

export default async function DevelopersIndex({ params }: { params: Promise<{ state: string }> }) {
  if ((await params).state !== "gujarat") notFound();
  const rows = listDevelopers().map((d) => ({ d, t: totalsOf(d) }));
  const districts = [...new Set(rows.map((r) => r.d.district))].sort();
  const crumbs: Crumb[] = [{ name: "India", path: "/" }, { name: "Gujarat", path: "/gujarat" }, { name: "Developers", path: "/gujarat/developers" }];
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(breadcrumbLd(crumbs)) }} />
      <div className="tpl-board tpl-city">
        <BoardHeader />
        <div className="b-w" style={{ display: "grid", gap: "12px", padding: "16px 24px 48px" }}>
          <Breadcrumbs crumbs={crumbs} />
          <div className="dash dev">
            <header className="dash-hd">
              <span className="b-e" style={{ color: "var(--k-text-FFC857)", fontSize: "13px", fontWeight: 700 }}>Developers · Gujarat · GujRERA register</span>
              <h1 className="b-h">Gujarat developers and builders</h1>
              <p className="dev-sub">{inr(rows.length)} builders with three or more registered projects. Each profile shows projects on a timeline, units, booking and declared build time.</p>
              <nav className="dev-nav" aria-label="Districts">{districts.map((x) => <a key={x} href={`#${x.toLowerCase().replace(/[^a-z]+/g, "-")}`}>{x}</a>)}</nav>
            </header>
            {districts.map((dist) => (
              <section key={dist} aria-labelledby={`h-${dist}`}>
                <h2 className="dg-h" id={dist.toLowerCase().replace(/[^a-z]+/g, "-")}><span id={`h-${dist}`}>{dist}</span></h2>
                <ol className="dr dx">
                  {rows.filter((r) => r.d.district === dist).sort((a, b) => b.t.units - a.t.units || b.d.projects.length - a.d.projects.length).map(({ d, t }) => (
                    <li key={d.slug}>
                      <span className="dr-n"><b><Link href={`/gujarat/developers/${d.slug}`}>{d.name}</Link></b><small>{d.type.toLowerCase()}</small></span>
                      <span data-label="Projects">{d.projects.length}</span>
                      <span data-label="Units declared">{t.units ? inr(t.units) : "not known"}</span>
                      <span data-label="Areas">{t.areas}</span>
                      <span data-label="Registering since">{t.firstYear ?? "not stated"}</span>
                    </li>
                  ))}
                </ol>
              </section>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
