"use client";
/* "Where is registered supply growing?" (Nash 2026-11-27, City pilot: "like the country, a list of growing areas with percentage in graphical form").
   Growth = projects that declared a start inside the window / projects registered BEFORE the window, per area, from the GujRERA register.
   It is a SUPPLY signal: prices have no area history yet, so no area price growth is claimed anywhere here. An area needs a base of at least
   MIN_BASE earlier projects to be ranked (1 -> 3 is not "+200%"); the rest are counted, not hidden. Window switch: 1 / 3 / 5 calendar years. */
import Link from "next/link";
import { useMemo, useState } from "react";
import { rankGrowth } from "@/lib/boards/area-brief";
import type { GrowthClientRow, GrowthRow } from "@/lib/growth-rows";

export type { GrowthClientRow, GrowthRow };

const MIN_BASE = 5, TOP = 12;
type W = "1" | "3" | "5";
const LABEL: Record<W, string> = { "1": "This year", "3": "Last 3 years", "5": "Last 5 years" };

export default function GrowingAreas({ rows, base, city, now, asOf, scopeNote }: { rows: GrowthClientRow[]; base: string; city: string; now: number; asOf: string; scopeNote?: string }) {
  const [w, setW] = useState<W>("3");
  const span = (n: W) => (n === "1" ? `${now}` : `${now - Number(n) + 1}–${now}`);
  const { ranked, thin } = useMemo(() => rankGrowth(rows, w, MIN_BASE, TOP), [rows, w]);
  const max = Math.max(1, ...ranked.map((r) => r.pct));
  return (
    <section id="growing" style={{ padding: "48px 0 0", scrollMarginTop: "16px" }} aria-labelledby="gr-h">
      <div className="b-w" style={{ display: "grid", gap: "14px" }}>
        <div>
          <span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>Growth · GujRERA register</span>
          <h2 id="gr-h" className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>Where is registered supply growing fastest in the {city} market?</h2>
          <p className="b-src" style={{ margin: "6px 0 0" }}>New projects that declared a start in the window, as a share of the projects registered in that area before it. A supply signal, not a price trend: prices have no area history yet. Areas need at least {MIN_BASE} earlier projects to be ranked.</p>
          {scopeNote && <p className="b-src" data-scope-note="" style={{ margin: "4px 0 0" }}>{scopeNote}</p>}
        </div>
        <div className="b-c" style={{ display: "grid", gap: "12px" }}>
          <div role="group" aria-label="Growth window" style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {(["1", "3", "5"] as W[]).map((n) => (
              <button key={n} type="button" aria-pressed={w === n} onClick={() => setW(n)} style={{ all: "unset", cursor: "pointer", boxSizing: "border-box", minHeight: "44px", padding: "0 16px", display: "inline-flex", alignItems: "center", borderRadius: "12px", fontWeight: 700, fontSize: "14px",
                background: w === n ? "var(--k-bg-FFC857)" : "var(--k-bg-15263D)", color: w === n ? "var(--k-text-0A1424)" : "var(--k-text-EAF0F6)", border: "1px solid var(--k-border-2E4663)" }}>{LABEL[n]} <span style={{ fontWeight: 500, marginLeft: "6px" }}>({span(n)})</span></button>))}
          </div>
          {ranked.length === 0 ? <p className="b-src" style={{ margin: 0 }}>No area has {MIN_BASE}+ earlier projects and a new declared start in this window.</p> : (
            <ol aria-label={`Areas ranked by supply growth, ${LABEL[w].toLowerCase()}`} style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: "4px" }}>
              {ranked.map((r, i) => (
                <li key={r.slug} data-growth-row="" data-tip={`${r.name}: +${r.pct.toFixed(0)}% · ${r.started[w]} new projects declared ${span(w)} on a base of ${r.before[w]} registered before · ${r.total} registered in total`}
                  style={{ display: "grid", gridTemplateColumns: "24px minmax(96px, 30%) 1fr 112px", gap: "8px", alignItems: "center", minHeight: "44px" }}>
                  <span style={{ color: "var(--k-text-8FA1B4)", fontSize: "13px" }}>{i + 1}</span>
                  <Link href={`${base}/${r.slug}`} style={{ color: "inherit", textDecoration: "underline", fontWeight: 600, fontSize: "14px", display: "inline-flex", alignItems: "center", minHeight: "44px" }}>{r.name}</Link>
                  <span aria-hidden="true" style={{ height: "14px", borderRadius: "7px", background: "var(--k-bg-1A2B42)" }}><span style={{ display: "block", height: "14px", borderRadius: "7px", width: `${Math.max(3, (r.pct / max) * 100)}%`, background: "var(--k-bg-2FC4B5)" }} /></span>
                  <span style={{ textAlign: "right", fontVariantNumeric: "tabular-nums", fontSize: "13px" }}><b style={{ fontSize: "15px" }}>+{r.pct.toFixed(0)}%</b><br /><span style={{ color: "var(--k-text-A9B8C8)" }}>{r.started[w]} new · {r.before[w]} before</span></span>
                </li>))}
            </ol>)}
          {thin > 0 && <p className="b-src" style={{ margin: 0 }}>{thin} more {thin === 1 ? "area" : "areas"} declared new projects in this window but {thin === 1 ? "has" : "have"} fewer than {MIN_BASE} earlier ones, so no percentage is shown (see the Table above).</p>}
          <details>
            <summary className="b-tb" style={{ display: "inline-flex", alignItems: "center", minHeight: "44px", listStyle: "none" }}>Table</summary>
            <div style={{ overflowX: "auto" }}><table style={{ width: "100%", minWidth: "420px", borderCollapse: "collapse", fontSize: "13px" }}>
              <thead><tr>{["Area", "Declared a start in the window", "Registered before", "Growth", "Total registered"].map((h) => <th key={h} style={{ textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" }}>{h}</th>)}</tr></thead>
              <tbody>{[...rows].filter((r) => r.started[w] > 0).sort((a, b) => b.started[w] - a.started[w]).map((r) => (
                <tr key={r.slug}><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.name}</td><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.started[w]}</td><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.before[w]}</td>
                  <td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.before[w] >= MIN_BASE ? `+${((r.started[w] / r.before[w]) * 100).toFixed(0)}%` : "base under 5"}</td><td style={{ padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" }}>{r.total}</td></tr>))}</tbody>
            </table></div>
          </details>
          <p className="b-src" data-basis="" style={{ margin: 0 }}>Matched projects by declared start year · calendar windows ending {now} · GujRERA register {asOf}. Declared starts are plans in the register, not construction.</p>
        </div>
      </div>
    </section>
  );
}
