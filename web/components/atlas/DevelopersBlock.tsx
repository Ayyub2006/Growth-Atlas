/* "Who is building here?" (Nash 2026-11-28): developers / builders and their registered projects, from the GujRERA PUBLIC project pages read by MacPc
   and joined to Atlas's stored register on the exact reg_no (platform/src/atlas_platform/promoters.py; data in web/data/promoters.json).
   Coverage is always worded against Atlas's stored GujRERA snapshot, in three explicit states: named, individuals (name withheld by design),
   not read yet. Ranking uses named promoters only. No contacts, no PAN, no individual's name exists in the data. */
import Link from "next/link";
import raw from "@/data/promoters.json";
import { inr } from "@/lib/format";
import { getDeveloperByKey } from "@/lib/developer-profile";

type Cov = { total: number; named: number; withheld: number; not_read: number };
type Proj = { reg_no: string; name: string; area: string | null; start: number | null };
type Promoter = { id: string; name: string; type: string; district: string; projects: number; records: number; areas: Record<string, number>; first_start: number | null; last_start: number | null; list: Proj[]; listed: number };
type AreaRow = { id: string; name: string; type: string; projects: number; district: string };
type Data = { as_of: string; batches: number; districts: Record<string, Cov>; area_coverage: Record<string, Cov>; promoters: Promoter[]; by_area: Record<string, AreaRow[]> };
const data = raw as unknown as Data;

const TYPE: Record<string, string> = { "PARTNERSHIP FIRM": "Partnership firm", COMPANY: "Company", "LIMITED LIABILITY PARTNERSHIP FIRM": "LLP", "Individual/Propritorship": "Individual / proprietor", TRUST: "Trust", Other: "Other" };
const typeOf = (t: string) => TYPE[t] ?? t;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const asOfText = (iso: string) => { const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : iso; };

export default function DevelopersBlock({ district, scopeName, areaSlug, areaName, basePath }: { district: string; scopeName: string; areaSlug?: string; areaName?: string; basePath: string }) {
  const cov = areaSlug ? data.area_coverage[areaSlug] : data.districts[district];
  if (!cov || cov.named + cov.withheld === 0) return null; // nothing read yet for this scope: say nothing rather than an empty block
  const rows: { id: string; district: string; name: string; type: string; projects: number; areas: number; list: Proj[]; span: string; records?: number }[] = areaSlug
    ? (data.by_area[areaSlug] ?? []).map((r) => {
        const full = data.promoters.find((p) => p.id === r.id && p.district === r.district);
        return { id: r.id, district: r.district, name: r.name, type: r.type, projects: r.projects, areas: 1, list: (full?.list ?? []).filter((x) => x.area === areaSlug), span: "" };
      })
    : data.promoters.filter((p) => p.district === district).slice(0, 15).map((p) => ({ id: p.id, district: p.district, name: p.name, type: p.type, projects: p.projects, areas: Object.keys(p.areas).length, list: p.list, records: p.records, span: p.first_start ? (p.first_start === p.last_start ? `${p.first_start}` : `${p.first_start}–${p.last_start}`) : "" }));
  if (rows.length === 0) return null;
  const max = Math.max(1, ...rows.map((r) => r.projects));
  const read = cov.named + cov.withheld;
  const where = areaName ?? scopeName;
  return (
    <section id="developers" style={{ padding: "48px 0 0", scrollMarginTop: "16px" }} aria-labelledby="dev-b-h">
      <div className="b-w" style={{ display: "grid", gap: "14px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-FFC857)" }}>Developers and builders · GujRERA public project pages</span>
          <h2 id="dev-b-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>Who is building in {where}?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }} data-dev-coverage="">
            Promoter read for {inr(read)} of {inr(cov.total)} registered projects in Atlas&apos;s GujRERA snapshot of {asOfText(data.as_of)}: <b>{inr(cov.named)}</b> with a named company, LLP or firm · <b>{inr(cov.withheld)}</b> by an individual or proprietor (name withheld by design) · <b>{inr(cov.not_read)}</b> not read yet. Projects registered since the snapshot are not included. Ranked by registered projects, named promoters only.
          </p>
        </div>
        <div className="b-c" style={{ display: "grid", gap: "6px" }}>
          <ol aria-label={`Developers ranked by registered projects in ${where}`} style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "4px" }}>
            {rows.map((r, i) => (
              <li key={`${r.id}-${i}`} data-developer="" data-tip={`${r.name} (${typeOf(r.type)}): ${r.projects} registered ${r.projects === 1 ? "project" : "projects"}${areaSlug ? ` in ${where}` : ` in ${r.areas} ${r.areas === 1 ? "area" : "areas"}${r.span ? `, declared starts ${r.span}` : ""}`}`}>
                <details>
                  <summary style={{ display: "grid", gridTemplateColumns: "24px minmax(120px, 34%) 1fr 96px", gap: "8px", alignItems: "center", minHeight: "44px", cursor: "pointer", listStyle: "none" }}>
                    <span style={{ color: "var(--k-text-8FA1B4)", fontSize: "13px" }}>{i + 1}</span>
                    <span style={{ fontWeight: 600, fontSize: "14px", overflowWrap: "anywhere" }}>{r.name}<br /><span style={{ fontWeight: 500, fontSize: "12px", color: "var(--k-text-A9B8C8)" }}>{typeOf(r.type)}{!areaSlug && r.areas > 0 ? ` · ${r.areas} ${r.areas === 1 ? "area" : "areas"}` : ""}</span></span>
                    <span aria-hidden="true" style={{ height: "12px", borderRadius: "6px", background: "var(--k-bg-1A2B42)" }}><span style={{ display: "block", height: "12px", borderRadius: "6px", width: `${Math.max(4, (r.projects / max) * 100)}%`, background: "var(--k-bg-FFC857)" }} /></span>
                    <span style={{ textAlign: "right", fontVariantNumeric: "tabular-nums", fontSize: "13px" }}><b style={{ fontSize: "15px" }}>{r.projects}</b> {r.projects === 1 ? "project" : "projects"}</span>
                  </summary>
                  {r.list.length > 0 && (
                    <ul style={{ margin: "4px 0 10px 32px", padding: 0, listStyle: "none", display: "grid", gap: "2px", fontSize: "13px" }}>
                      {r.list.map((p) => (
                        <li key={p.reg_no} style={{ display: "flex", flexWrap: "wrap", gap: "2px 10px", minHeight: "28px", alignItems: "center" }}>
                          <span style={{ fontWeight: 600 }}>{p.name}</span>
                          {p.area ? <Link href={`${basePath}/${p.area}`} style={{ color: "inherit", textDecoration: "underline" }}>{p.area.replace(/-/g, " ")}</Link> : <span style={{ color: "var(--k-text-A9B8C8)" }}>area not matched</span>}
                          {p.start ? <span style={{ color: "var(--k-text-A9B8C8)" }}>declared start {p.start}</span> : null}
                        </li>))}
                      {r.projects > r.list.length && <li className="b-src" style={{ margin: 0 }}>and {r.projects - r.list.length} more registered projects</li>}
                      {(r.records ?? 1) > 1 && <li className="b-src" style={{ margin: 0 }}>GujRERA holds this name under {r.records} separate promoter records (one per registration); they are grouped here by registered name.</li>}
                    </ul>)}
                  {(() => {
                    const dv = getDeveloperByKey(r.id, r.district);
                    return dv?.indexable ? <p style={{ margin: "0 0 10px 32px", fontSize: "13px" }}><Link href={`/gujarat/developers/${dv.slug}`} data-developer-profile-link="" style={{ color: "inherit", fontWeight: 600, textDecoration: "underline" }}>Full developer profile: all {dv.projects.length} projects, units, booking and build time</Link></p> : null;
                  })()}
                </details>
              </li>))}
          </ol>
        </div>
        <p className="b-src" data-basis="" style={{ margin: 0 }}>Source: GujRERA public project pages (company, LLP and firm names as registered; individuals&apos; names are not stored), read {data.batches} {data.batches === 1 ? "batch" : "batches"} so far, joined on the exact registration number. A developer is one registered name and constitution: GujRERA keeps a separate promoter record per registration, and unrelated firms can share a name. Counts are registered projects, not units, sales or quality.</p>
      </div>
    </section>
  );
}
