/* The KPI strip (3-5 tiles): value, label, and a sub-line carrying n/date or scope. */
export type KpiTile = { v: string; label: string; sub: string; wide?: boolean }; // wide: full-width tile (a range that must not wrap), value kept on one line

export default function KpiStrip({ tiles }: { tiles: KpiTile[] }) {
  return (
    <div data-report-kpis="" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "10px" }}>
      {tiles.map((t) => (
        <div key={t.label} style={{ background: "var(--k-bg-15263D)", borderRadius: "14px", padding: "12px 14px", display: "grid", gap: "2px", ...(t.wide ? { gridColumn: "1 / -1" } : null) }}>
          <b className="b-h" style={{ fontSize: "26px", fontWeight: 700, fontVariantNumeric: "tabular-nums", ...(t.wide ? { whiteSpace: "nowrap" } : null) }}>{t.v}</b>
          <span style={{ fontSize: "13px", fontWeight: 600 }}>{t.label}</span>
          <span className="b-src" style={{ margin: 0 }}>{t.sub}</span>
        </div>
      ))}
    </div>
  );
}
