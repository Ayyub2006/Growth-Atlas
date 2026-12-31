/* RERA by state, a DATED snapshot: projects registered as on 17 Mar 2025 (MoHUA annexure tabled in the Lok Sabha), never
   mixed with the current national dashboard figure. A reported 0 and a source "--" share the hatch, but the legend, the
   tooltips and the table name each case. */
import PolygonChoropleth, { type ChoroRow } from "@/components/atlas/PolygonChoropleth";
import data from "@/lib/data/rera-states-2025-03-17.json";
import { RERA_BINS, reraBin } from "@/lib/boards/rera-map";
import { inr, slugify } from "@/lib/format";

const S = data.states as Record<string, { projects: number; agents: number } | null>;

/** The RERA choropleth card. It lives in the home map switch (IndiaMapSwitch), near the top. */
export function ReraStateChoropleth() {
  // JobLens-style lead (Third Eye): one computed insight + an action above the map; the caveats sit in the note below it
  const leader = Object.entries(S).reduce<[string, number]>((m, [n, v]) => ((v?.projects ?? -1) > m[1] ? [n, v!.projects] : m), ["", -1]);
  const rows: ChoroRow[] = Object.entries(S).sort(([a, x], [b, y]) => (y?.projects ?? -1) - (x?.projects ?? -1) || a.localeCompare(b)).map(([name, v]) => ({
    name, href: `/${slugify(name)}`, bin: reraBin(v?.projects),
    value: v == null ? "not reported" : v.projects === 0 && v.agents === 0 ? "0 reported" : `${inr(v.projects)} · ${inr(v.agents)} agents`,
    tip: v == null ? `${name}: not reported in the annexure (as on 17 Mar 2025).` : `${name}: ${inr(v.projects)} projects and ${inr(v.agents)} agents registered under RERA, as on 17 Mar 2025.`,
  }));
  return (
    <PolygonChoropleth anchorId="rera-state-map" skipTo={{ href: "#rera-top", label: "Skip map to state ranking" }} dataAttr="rera-map" frameClass="mapframe-india" title="RERA registrations by state, March 2025"
      sub={`${leader[0]} leads with ${inr(leader[1])} projects registered under RERA (17 Mar 2025). Select a state to explore it.`}
      label="RERA projects registered by state, 17 March 2025" url="/geo/states.json" kind="states"
      bbox={[[68.1, 6.7], [97.5, 37.1]]} center={[82.8, 22.5]} zoom={3.4} bins={RERA_BINS} rows={rows}
      columns={["State or UT", "Projects · agents"]} credit="Boundaries: Survey of India, via NWDP (2025)" noneLabel="0 reported or not reported"
      note={`Projects registered under RERA by state as on 17 Mar 2025 (India total then: ${inr(data.totals.projects)} projects, ${inr(data.totals.agents)} agents). Registrations do not equal listings or demand. Select a state on the map to open its Growth Atlas page; the table offers the same links. An older, dated snapshot: the current national total elsewhere on this page comes from a different source and date. Source: MoHUA "RERA Implementation Progress Report" as on 17 Mar 2025, annexed to Lok Sabha Unstarred Question 3299 (20 Mar 2025). Registrations, not homes for sale. Haryana counts its two authorities together. Boundaries: Survey of India, via National Water Data Portal (2025).`} />
  );
}

/** Ranked list from the SAME dated table as the map (raw counts, no shares). It sits beside or right after the map, in the same switch panel. */
export default function ReraTopList() {
  const top = Object.entries(S).filter((e): e is [string, { projects: number; agents: number }] => !!e[1] && e[1].projects > 0)
    .sort((a, b) => b[1].projects - a[1].projects || a[0].localeCompare(b[0])).slice(0, 12); // ties broken by name
  const max = top[0]?.[1].projects ?? 1;
  return (
      <div className="b-c" data-rera-top="" id="rera-top" tabIndex={-1} role="group" aria-labelledby="rera-top-h" style={{ flex: "1 1 300px", minWidth: 0, scrollMarginTop: "12px" }}>
        <div className="b-h" id="rera-top-h" style={{ fontSize: "20px", fontWeight: 600 }}>Most projects registered</div>
        <p className="b-src" style={{ margin: 0 }}>Top 12 of 36 states and UTs, as on 17 Mar 2025 (same table as the map). Bar length is relative to {top[0]?.[0] ?? "the top state"}; it is not a map colour bin.</p>
        <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: "2px" }}>
          {top.map(([name, v], i) => (
            <li key={name}>
              <a href={`/${slugify(name)}`} className="rank-row">
                <span style={{ width: "18px", color: "var(--k-text-A9B8C8)" }}>{i + 1}</span>
                <span className="rank-name">{name}</span>
                <span aria-hidden="true" style={{ flex: 1, minWidth: "40px", height: "12px", borderRadius: "6px", background: "var(--k-bg-1A2B42)" }}><span style={{ display: "block", height: "12px", borderRadius: "6px", background: "var(--s4)", width: `${(v.projects / max) * 100}%` }} /></span>
                <span style={{ width: "52px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{inr(v.projects)}</span>
                <span aria-hidden="true" style={{ color: "var(--k-text-A9B8C8)" }}>›</span>
              </a>
            </li>
          ))}
        </ol>
        <p className="b-src" style={{ marginTop: "auto" }}>Projects registered under RERA, not homes for sale. <a href="#rera-map-table" style={{ color: "inherit", textDecoration: "underline", display: "inline-block", minHeight: "24px" }}>Jump to the full table (all 36 states and UTs)</a>.</p>
      </div>
  );
}
