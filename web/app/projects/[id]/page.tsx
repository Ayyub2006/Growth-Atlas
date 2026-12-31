import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import Breadcrumbs from "@/components/Breadcrumbs";
import { getLocality, getProject } from "@/lib/api";
import { dmy, money, slugify } from "@/lib/format";
import { breadcrumbLd, ldScript, projectRobots, robotsMeta, type Crumb } from "@/lib/seo";

type Params = { id: string };

async function load(id: string) {
  if (!/^\d{1,12}$/.test(id)) notFound();
  const p = await getProject(id);
  if (!p) notFound();
  return p;
}

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const p = await load((await params).id);
  return { title: p.name, description: `${p.name}: GujRERA register record with declared start and completion dates.`, robots: robotsMeta(projectRobots()), alternates: { canonical: `/projects/${p.entity_id}` } };
}

export default async function ProjectPage({ params }: { params: Promise<Params> }) {
  const p = await load((await params).id);
  const loc = p.locality_slug && p.city ? await getLocality(p.locality_slug, p.city) : null;
  const crumbs: Crumb[] = [{ name: "India", path: "/" }];
  if (loc) {
    crumbs.push({ name: loc.state, path: `/${slugify(loc.state)}` }, { name: loc.city, path: `/${slugify(loc.state)}/${slugify(loc.city)}` }, { name: loc.name, path: loc.url });
  }
  crumbs.push({ name: p.name, path: `/projects/${p.entity_id}` });
  const d = p.declared_unit_price;
  const bounds = d.declared_unit_price_min !== null && d.declared_unit_price_max !== null ? `${money(d.declared_unit_price_min)} to ${money(d.declared_unit_price_max)}` : "not stated";
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(breadcrumbLd(crumbs)) }} />
      <Breadcrumbs crumbs={crumbs} />
      <h1>{p.name}</h1>
      <p className="headline">{p.completion_date ? `${p.name} declares completion on ${dmy(p.completion_date)}` : `${p.name} has no declared completion date in the register`}</p>
      <p className="sub">Name, registration, dates and price bounds come from the GujRERA register export. A declared date is not proof of construction progress.</p>
      <div className="split wide" style={{ marginTop: 16 }}>
        <div className="card">
          <h2>Milestones</h2>
          {p.milestones.length === 0 ? <div className="empty">No dated milestones in the register export.</div> : (
            <ol className="tl">
              {p.milestones.map((m) => (
                <li key={m.label}><time dateTime={m.date}>{dmy(m.date)}</time> <span className="tag">Register</span><br />{m.label}</li>
              ))}
            </ol>
          )}
          <p className="sub">Quarterly progress milestones need the GujRERA quarterly update feed and are not shown until it is loaded.</p>
        </div>
        <div className="card">
          <h2>Register details</h2>
          <dl className="kv">
            <dt>RERA number</dt><dd style={{ overflowWrap: "anywhere" }}>{p.reg_no ?? "not stated"}</dd>
            <dt>Type</dt><dd>{p.ptype ?? "not stated"}</dd>
            <dt>Address</dt><dd>{p.address ?? "not stated"}</dd>
            <dt>District</dt><dd>{p.district ?? "not stated"}</dd>
            <dt>Declared unit-price bounds</dt><dd>{bounds} <span className="sub">({d.label}; not asking prices{d.quality_note ? `; ${d.quality_note}` : ""})</span></dd>
          </dl>
        </div>
      </div>
      {loc && <p style={{ marginTop: 16 }}><Link className="btn ghost" href={loc.url}>Back to {loc.name}</Link></p>}
    </>
  );
}
