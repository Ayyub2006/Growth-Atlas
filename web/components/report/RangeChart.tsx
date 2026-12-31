/* A range chart that SHOWS its numbers (Nash 2026-11-27: "no numbers to derive and understand"). Each row: label, listing count, a bar
   (thin line = full observed range, thick = middle 80%), and the low / typical / high figures written under it. Two scales:
   "own" (each row on its own range; the numbers carry the comparison) and "shared" (one axis for all rows, with min and max ticks).
   The same figures are in a table (details) and in the aria-label, so nothing is only in the picture. */
import type { RangeRow } from "@/lib/boards/area-brief";
import ReportBlock from "@/components/report/ReportBlock";
import type { Basis } from "@/lib/report-basis";

type Props = { id?: string; title: string; takeaway?: string; rows: RangeRow[]; fmt: (v: number) => string; color?: string; soft?: string; scale?: "own" | "shared"; unitNote: string; basis: Basis; className?: string };

const cell = { padding: "6px 8px 6px 0", borderTop: "1px solid var(--k-border-1A2B42)" } as const;
const head = { textAlign: "left", padding: "6px 8px 6px 0", color: "var(--k-text-A9B8C8)" } as const;

export default function RangeChart({ id, title, takeaway, rows, fmt, color = "#2FC4B5", soft = "#23807F", scale = "own", unitNote, basis, className }: Props) {
  if (rows.length === 0) return null;
  const gmin = Math.min(...rows.map((r) => r.low)), gmax = Math.max(...rows.map((r) => r.high));
  const pos = (r: RangeRow) => {
    const lo = scale === "shared" ? gmin : r.low, hi = scale === "shared" ? gmax : r.high, span = Math.max(hi - lo, 1e-9);
    const L = ((r.low - lo) / span) * 100, W = Math.max(((r.high - r.low) / span) * 100, 1.5);
    const tl = r.tl ?? r.low, th = r.th ?? r.high;
    return { L, W, TL: ((tl - lo) / span) * 100, TW: Math.max(((th - tl) / span) * 100, 1.5) };
  };
  const table = (
    <div style={{ overflowX: "auto", maxWidth: "100%" }} tabIndex={0} role="region" aria-label={`${title}: data table (scrolls sideways on a small screen)`}>
    <table style={{ width: "100%", minWidth: "420px", borderCollapse: "collapse", fontSize: "13px" }}>
      <thead><tr><th style={head}>Type</th><th style={head}>Listings</th><th style={head}>Lowest</th><th style={head}>Typical (middle 80%)</th><th style={head}>Highest</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.label}><td style={cell}>{r.label}</td><td style={cell}>{r.n}</td><td style={cell}>{fmt(r.low)}</td><td style={cell}>{r.tl != null && r.th != null ? `${fmt(r.tl)} – ${fmt(r.th)}` : "too few listings for a typical band"}</td><td style={cell}>{fmt(r.high)}</td></tr>)}</tbody>
    </table>
    </div>
  );
  return (
    <ReportBlock id={id} title={title} takeaway={takeaway} basis={basis} table={table} className={className ?? "b-c"}>
      <div style={{ display: "grid", gap: "16px" }}>
        {rows.map((r) => {
          const p = pos(r);
          return (
            <div key={r.label} role="img" aria-label={`${title}, ${r.label}: ${r.n} listings, lowest ${fmt(r.low)}, ${r.tl != null && r.th != null ? `typical ${fmt(r.tl)} to ${fmt(r.th)}, ` : ""}highest ${fmt(r.high)}`} style={{ display: "grid", gap: "6px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "8px", fontWeight: 700, fontSize: "15px" }}>
                <span>{r.label}</span>{r.n > 0 && <span style={{ fontWeight: 600, fontSize: "13px", color: "var(--k-text-A9B8C8)" }}>{r.n} listings</span>}
              </div>
              <div aria-hidden="true" data-tip={`${r.label}${r.n > 0 ? ` · ${r.n} listings` : ""} · Low ${fmt(r.low)}${r.tl != null && r.th != null ? ` · Typical ${fmt(r.tl)} – ${fmt(r.th)}` : ""} · High ${fmt(r.high)}`} style={{ position: "relative", height: "22px", paddingTop: "4px", boxSizing: "border-box" }}>
                <i style={{ position: "absolute", top: "10px", height: "2px", left: `${p.L}%`, width: `${p.W}%`, background: soft }} />
                <b style={{ position: "absolute", top: "6px", height: "10px", borderRadius: "5px", left: `${p.TL}%`, width: `${p.TW}%`, background: color }} />
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "2px 8px", fontSize: "13px", fontVariantNumeric: "tabular-nums" }}>
                <span><span style={{ color: "var(--k-text-A9B8C8)" }}>Low </span><b>{fmt(r.low)}</b></span>
                <span>{r.tl != null && r.th != null ? <><span style={{ color: "var(--k-text-A9B8C8)" }}>Typical </span><b>{fmt(r.tl)} – {fmt(r.th)}</b></> : <span style={{ color: "var(--k-text-A9B8C8)" }}>few listings: range only</span>}</span>
                <span><span style={{ color: "var(--k-text-A9B8C8)" }}>High </span><b>{fmt(r.high)}</b></span>
              </div>
            </div>
          );
        })}
        {scale === "shared" && <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", color: "var(--k-text-A9B8C8)", borderTop: "1px solid var(--k-border-22364F)", paddingTop: "4px" }}><span>{fmt(gmin)}</span><span>one shared scale</span><span>{fmt(gmax)}</span></div>}
        <p className="b-src" style={{ margin: 0 }}>{unitNote}</p>
      </div>
    </ReportBlock>
  );
}
