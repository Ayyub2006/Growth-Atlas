/* Bopal pilot (Nash 2026-11-27): what the GujRERA register says about THIS area beyond the completion chart: when projects launched and what kind
   of projects they are. Same kit and grammar as every report block (takeaway, visual, table, measure-aware footer). Counts are matched projects,
   never units, listings, demand or prices. Omitted entirely when the area has no matched project. */
import BarsList from "@/components/report/BarsList";
import Columns from "@/components/report/Columns";
import ReportBlock from "@/components/report/ReportBlock";
import type { LocalityPage } from "@/lib/api";
import { dmy, inr } from "@/lib/format";

const cell = { padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" } as const;
const head = { textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" } as const;
const fill = (ys: { key: number | string; projects: number }[]) => {
  const m = new Map(ys.filter((y) => Number.isFinite(Number(y.key))).map((y) => [Number(y.key), y.projects]));
  if (!m.size) return [];
  const lo = Math.min(...m.keys()), hi = Math.max(...m.keys());
  return Array.from({ length: hi - lo + 1 }, (_, i) => ({ key: String(lo + i), v: m.get(lo + i) ?? 0 }));
};
const sum = (rows: { v: number }[]) => rows.reduce((a, r) => a + r.v, 0);

export default function AreaSupplyInsights({ loc, districtTotal, scope }: { loc: LocalityPage; districtTotal: number | null; scope?: string }) {
  const where = scope ?? loc.name;
  const n = loc.supply.projects.value ?? 0;
  if (n === 0) return null;
  const date = dmy(loc.rera_as_of ?? loc.supply.projects.as_of ?? null);
  const start = fill(loc.supply_by_start_year);
  const peak = start.reduce((b, r) => (r.v > b.v ? r : b), { key: "", v: 0 });
  const types = [...loc.types].sort((a, b) => b.projects - a.projects);
  const typed = types.reduce((a, t) => a + t.projects, 0);
  const lead = types[0];
  const share = districtTotal ? (n / districtTotal < 0.01 ? "<1" : String(Math.round((n / districtTotal) * 100))) : null;
  return (
    <section id="supply-insights" style={{ padding: "48px 0 0" }} aria-labelledby="si-h">
      <div className="b-w" style={{ display: "grid", gap: "20px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>Supply · GujRERA register · pilot</span>
          <h2 id="si-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>What projects are registered in {where}, and when did they declare a start?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }}>{inr(n)} registered projects {scope ? "are in" : "are matched to"} {where}{districtTotal && share && !scope ? `, ${share}% of the ${inr(districtTotal)} in ${loc.city} district` : ""}. Projects, not units, listings, demand or prices.</p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))", gap: "20px", alignItems: "start" }}>
          {start.length > 0 && (
            <ReportBlock id="si-start" title="Declared start years" takeaway={peak.key ? `Most declared starts fall in ${peak.key} (${peak.v} of ${inr(sum(start))} with a declared start).` : undefined}
              basis={{ kind: "projects", matched: sum(start), total: n, measure: `by declared start year, ${start[0].key}–${start[start.length - 1].key}, every year shown`, date }}
              table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Start year</th><th style={head}>Projects</th></tr></thead><tbody>{start.map((r) => <tr key={r.key}><td style={cell}>{r.key}</td><td style={cell}>{r.v}</td></tr>)}</tbody></table>}>
              <Columns rows={start} label={`${loc.name}: projects by declared start year`} accentFrom={String(new Date().getFullYear())} />
            </ReportBlock>
          )}
          {types.length > 0 && (
            <ReportBlock id="si-types" title="What kind of projects" takeaway={lead ? `${String(lead.key)} is the most common declared type (${lead.projects} of ${inr(typed)}).` : undefined}
              basis={{ kind: "projects", matched: typed, total: n, measure: "by declared project type", date }}
              table={<table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}><thead><tr><th style={head}>Type</th><th style={head}>Projects</th></tr></thead><tbody>{types.map((t) => <tr key={String(t.key)}><td style={cell}>{String(t.key)}</td><td style={cell}>{t.projects}</td></tr>)}</tbody></table>}>
              <BarsList label={`${loc.name}: projects by declared type`} rows={types.map((t) => ({ key: String(t.key), label: String(t.key), v: t.projects }))} />
            </ReportBlock>
          )}
        </div>
      </div>
    </section>
  );
}
