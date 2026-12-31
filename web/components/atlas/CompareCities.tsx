"use client";
/* Card 4: compare any two RBI cities on the shared index base (2022-23 = 100). Two native selects (keyboard, no library),
   SVG lines, a table of every quarter for the same numbers. */
import { useState } from "react";
import { twoCityLines } from "@/lib/boards/india-cards";

type Pt = { period: string; as_of: string; value: number; yoy_pct: number | null };

export default function CompareCities({ series, base }: { series: Record<string, Pt[]>; base: string }) {
  const cities = Object.keys(series).sort();
  const [a, setA] = useState(cities.includes("Ahmedabad") ? "Ahmedabad" : cities[0]);
  const [b, setB] = useState(cities.includes("Mumbai") ? "Mumbai" : cities[1]);
  const W = 560, H = 160;
  const l = twoCityLines(series[a] ?? [], series[b] ?? [], W, H);
  const sel = { maxWidth: "100%", minWidth: 0, minHeight: "44px", padding: "0 10px", borderRadius: "10px", border: "1px solid var(--k-border-2E4663)", background: "var(--k-bg-15263D)", color: "var(--k-text-EAF0F6)", font: "inherit" } as const;
  return (
    <div className="b-c" data-card="compare" style={{ flex: "1 1 min(100%, 520px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>Compare two cities</div>
      <p className="b-src" style={{ margin: 0 }}>RBI house price index, both on the base {base} = 100, so the lines share one scale. Registered sales, quarterly.</p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "8px 12px", alignItems: "center" }}>
        <label style={{ display: "flex", alignItems: "center", gap: "6px", minWidth: 0, maxWidth: "100%" }}><span aria-hidden="true" style={{ width: "14px", height: "3px", background: "var(--k-bg-2FC4B5)" }} />City A <select value={a} onChange={(e) => setA(e.target.value)} style={sel}>{cities.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label style={{ display: "flex", alignItems: "center", gap: "6px", minWidth: 0, maxWidth: "100%" }}><span aria-hidden="true" style={{ width: "14px", height: "3px", background: "var(--k-bg-F0825A)" }} />City B <select value={b} onChange={(e) => setB(e.target.value)} style={sel}>{cities.map((c) => <option key={c}>{c}</option>)}</select></label>
      </div>
      <svg viewBox={`-4 -6 ${W + 8} ${H + 12}`} role="img" aria-label={`${a} ${l.last.a ?? "–"} and ${b} ${l.last.b ?? "–"} index points in ${l.labels.at(-1) ?? ""}`} style={{ width: "100%", height: "auto" }}>
        <line x1="0" x2={W} y1={H} y2={H} style={{ stroke: "var(--k-border-22364F)" }} />
        <path d={l.a} fill="none" stroke="#2FC4B5" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
        <path d={l.b} fill="none" stroke="#F0825A" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
        {[[a, l.pa], [b, l.pb]].map(([name, pts]) => (pts as typeof l.pa).map((p) => <circle key={`${name}${p.period}`} cx={p.x} cy={p.y} r="8" fill="transparent" tabIndex={0} data-tip={`${name}, ${p.period}: index ${p.value.toFixed(1)}${p.yoy == null ? "" : `, ${p.yoy >= 0 ? "+" : ""}${p.yoy.toFixed(1)}% on a year earlier`}`} />))}
      </svg>
      <p className="b-src" style={{ margin: 0 }}>{l.labels[0]} to {l.labels.at(-1)} · range shown {l.min.toFixed(1)} to {l.max.toFixed(1)} · latest {a} {l.last.a ?? "–"}, {b} {l.last.b ?? "–"}{series[a]?.at(-1)?.period?.includes("2026-27") ? " (latest quarter provisional)" : ""}</p>
    </div>
  );
}
