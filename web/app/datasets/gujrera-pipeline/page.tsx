import type { Metadata } from "next";
import Link from "next/link";
import Breadcrumbs from "@/components/Breadcrumbs";
import { getGujraPipeline } from "@/lib/api";
import { PIPE_API, PIPE_PATH, STATUS_COLOR, allPipelines, pipelineJsonLd } from "@/lib/gujrera-pipeline";
import { dmy, inr, slugify } from "@/lib/format";
import { INDEX, NOINDEX, ldScript, robotsMeta, siteUrl } from "@/lib/seo";

export async function generateMetadata(): Promise<Metadata> {
  const d = await getGujraPipeline().catch(() => null);
  return {
    title: "GujRERA project pipeline by district: recorded status and declared units",
    description: d && d.total > 0
      ? `Registered projects in ${[...new Set(d.rows.map((r) => r.district))].sort().join(", ")} by the register's recorded status, declared units and a labelled completion-date comparison, with observation dates and a JSON link.`
      : "Registered projects in the covered Gujarat districts by the register's recorded status, declared units and a labelled completion-date comparison, with observation dates and a JSON link.",
    alternates: { canonical: PIPE_PATH },
    robots: robotsMeta(d && d.total > 0 ? INDEX : NOINDEX),
  };
}

export default async function GujraPipelinePage() {
  const d = await getGujraPipeline().catch(() => null);
  const ps = d ? allPipelines(d.rows, d.coverage, slugify) : [];
  const crumbs = [{ name: "India", path: "/" }, { name: "GujRERA project pipeline", path: PIPE_PATH }];
  if (!d || ps.length === 0) return (<><Breadcrumbs crumbs={crumbs} /><h1>GujRERA project pipeline</h1><p>This dataset is not published yet.</p></>);
  const total = ps.reduce((a, p) => a + p.total, 0);
  const lo = ps.map((p) => p.asOfMin).sort()[0];
  const hi = ps.map((p) => p.asOf).sort().reverse()[0];
  const statuses = ["new", "ongoing", "completed", "other"].filter((s) => ps.some((p) => p.statuses.some((x) => x.status === s)));
  const count = (p: (typeof ps)[number], s: string) => p.statuses.find((x) => x.status === s)?.projects ?? 0;
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ldScript(pipelineJsonLd(d.id, ps, siteUrl())) }} />
      <Breadcrumbs crumbs={crumbs} />
      <h1>GujRERA project pipeline</h1>
      <p className="headline">{inr(total)} registered projects in {ps.length} Gujarat {ps.length === 1 ? "district" : "districts"}, by the register&apos;s recorded status</p>
      <p className="b-src" data-pipe-scope="">Whole districts, not city limits. {ps.length} {ps.length === 1 ? "district" : "districts"} only ({ps.map((p) => p.district).join(", ")}): every other district has the full GujRERA register without this status and unit detail. This adds to the register and replaces nothing.</p>
      <p className="b-src" data-pipe-range="">Observed {lo === hi ? dmy(lo) : `${dmy(lo)} to ${dmy(hi)}`}. Each district shows its latest drop, so dates differ by district.</p>

      <section aria-labelledby="gp-t"><h2 id="gp-t">District by district</h2>
        <p className="b-src only-narrow" data-swipe-note="">Swipe the table sideways to see every column →</p>
        <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label="Project pipeline by district (scrolls sideways on a small screen)">
          <table className="plain-table" style={{ minWidth: "760px" }} data-pipe-table="">
            <thead><tr><th scope="col">District</th><th scope="col">Projects</th>{statuses.map((s) => <th key={s} scope="col"><span aria-hidden="true" style={{ display: "inline-block", width: "10px", height: "10px", borderRadius: "2px", marginRight: "6px", background: STATUS_COLOR[s] }} />{s === "other" ? "Other / unrecorded" : s[0].toUpperCase() + s.slice(1)}</th>)}<th scope="col">Completion date passed, not completed</th><th scope="col">Residential units</th><th scope="col">Commercial units</th><th scope="col">Other units</th><th scope="col">Observed</th></tr></thead>
            <tbody>{ps.map((p) => (
              <tr key={p.district} data-pipe-row={p.district}>
                <th scope="row"><Link href={`/gujarat/${slugify(p.district)}`}>{p.district}</Link></th>
                <td>{inr(p.total)}</td>
                {statuses.map((s) => <td key={s}>{inr(count(p, s))}</td>)}
                <td>{inr(p.completionPassed)}</td><td>{inr(p.units.residential)}</td><td>{inr(p.units.commercial)}</td><td>{inr(p.units.other)}</td>
                <td>{p.asOfMin === p.asOf ? dmy(p.asOf) : `${dmy(p.asOfMin)} to ${dmy(p.asOf)}`}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
        <p className="b-src">A district name opens its Growth Atlas city page, which shows the same figures as a block. Units are counted for the {inr(ps.reduce((a, p) => a + p.withUnits, 0))} projects that have a unit inventory.</p>
      </section>

      <section aria-labelledby="gp-how"><h2 id="gp-how">What the figures mean</h2>
        <ul data-pipe-method="">
          <li><b>Status</b> is the registration status the register records (new, ongoing, completed). It is not construction progress and not a delivery promise.</li>
          <li><b>Completion date passed, not completed</b> counts projects whose declared completion date is earlier than the observation date while the recorded status is not &ldquo;completed&rdquo;. It compares two register fields: it is not verified late delivery and not a forecast, and the register may simply not have been updated.</li>
          <li><b>Units</b> are what promoters declared in the register&apos;s unit inventory, by class. They are not homes sold or finished.</li>
          <li>The register&apos;s own months-delayed field is zero everywhere in this capture, so no delay is shown.</li>
          <li>Aggregates only: no promoter, project or contact is published here.</li>
        </ul>
        <details className="b-src" style={{ marginTop: "8px" }} data-pipe-source-note="">
          <summary style={{ cursor: "pointer", minHeight: "44px", display: "inline-flex", alignItems: "center", textDecoration: "underline", textUnderlineOffset: "3px" }}>Full source note</summary>
          <p className="sub">{d.caveats}</p>
        </details>
      </section>

      <section aria-labelledby="gp-get"><h2 id="gp-get">Get the data</h2>
        {/* eslint-disable @next/next/no-html-link-for-pages -- JSON endpoints, not pages */}
        <p style={{ overflowWrap: "anywhere" }}>JSON, scoped by <code>district</code>: <a href={PIPE_API}>Open dataset JSON</a> (for example <a href={`${PIPE_API}?district=Surat`}>Surat only</a>). The coverage receipt travels with it. The catalog of all datasets is <a href="/api/v1/datasets">here</a>. See also <Link href="/datasets/gujarat-listings">the Gujarat asking-price dataset</Link> and <Link href="/data-credits">data credits</Link>.</p>
        {/* eslint-enable @next/next/no-html-link-for-pages */}
        <p className="b-src">Source: GujRERA register export, captured and delivered by MacPc.</p>
      </section>
    </>
  );
}
