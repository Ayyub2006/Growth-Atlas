/* Vertical columns by year (server SVG). Text renders >= 11px at phone width (viewBox 340 wide, font 12); the value sits above each bar. */
export type Col = { key: string; v: number };

export default function Columns({ rows, label, accentFrom, unit = "projects" }: { rows: Col[]; label: string; accentFrom?: string; unit?: string }) {
  if (rows.length === 0) return <p className="b-src" style={{ margin: 0 }}>No dated projects to chart.</p>;
  const W = 340, HT = 150, top = 18, bottom = 24, bw = Math.min(40, (W - 8) / rows.length - 6), max = Math.max(...rows.map((r) => r.v), 1);
  const x = (i: number) => 4 + (i + 0.5) * ((W - 8) / rows.length), h = (v: number) => ((HT - top - bottom) * v) / max;
  const every = rows.length > 9 ? 2 : 1;
  return (
    <svg viewBox={`0 0 ${W} ${HT}`} role="img" aria-label={`${label}: ${rows.map((r) => `${r.key} ${r.v}`).join(", ")}`} style={{ width: "100%", height: "auto", display: "block" }}>
      <line x1="4" x2={W - 4} y1={HT - bottom} y2={HT - bottom} stroke="var(--k-stroke-1E3149)" />
      {rows.map((r, i) => (
        <g key={r.key} data-tip={`${r.key}: ${r.v.toLocaleString("en-IN")} ${r.v === 1 ? unit.replace(/s$/, "") : unit}${accentFrom !== undefined && r.key >= accentFrom ? " (this year or later: a planned date)" : ""}`}>
          <rect x={x(i) - (W - 8) / rows.length / 2} y={top} width={(W - 8) / rows.length} height={HT - top - bottom} fill="transparent" />
          <rect x={x(i) - bw / 2} y={HT - bottom - h(r.v)} width={bw} height={Math.max(h(r.v), 1)} rx="3" style={{ fill: accentFrom !== undefined && r.key >= accentFrom ? "var(--k-bg-FFC857)" : "var(--k-bg-2FC4B5)" }} />
          <text x={x(i)} y={HT - bottom - h(r.v) - 4} textAnchor="middle" fontSize="12" style={{ fill: "var(--k-text-EAF0F6)" }}>{r.v}</text>
          {i % every === 0 && <text x={x(i)} y={HT - 6} textAnchor="middle" fontSize="12" style={{ fill: "var(--k-text-A9B8C8)" }}>{r.key}</text>}
        </g>
      ))}
    </svg>
  );
}
