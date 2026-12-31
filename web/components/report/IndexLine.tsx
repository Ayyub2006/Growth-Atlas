/* A small line for ONE index series (city level): latest value, change over the year, last 16 points. Never an area trend. */
import type { IndexNumber } from "@/lib/api";
import { fmtPeriod, pct } from "@/lib/format";

export default function IndexLine({ title, pts }: { title: string; pts: IndexNumber[] }) {
  const p = pts.slice(-16), last = p[p.length - 1];
  if (!last) return null;
  const vs = p.map((q) => q.value), lo = Math.min(...vs), hi = Math.max(...vs), W = 300, HT = 70;
  const X = (i: number) => 4 + (i / Math.max(p.length - 1, 1)) * (W - 8), Y = (v: number) => HT - 6 - ((v - lo) / Math.max(hi - lo, 1e-9)) * (HT - 14);
  return (
    <>
      <div style={{ display: "flex", alignItems: "baseline", gap: "10px", flexWrap: "wrap" }}>
        <span className="b-h" style={{ fontSize: "28px", fontVariantNumeric: "tabular-nums" }}>{last.value.toFixed(1)}</span>
        <span style={{ fontSize: "13px", fontWeight: 600 }}>{last.yoy_pct != null ? `${pct(last.yoy_pct)} over the year` : "change not published"} · {fmtPeriod(last.period, last.provisional)}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${HT}`} role="img" aria-label={`${title}: ${p.length} points, latest ${last.value.toFixed(1)} in ${fmtPeriod(last.period, last.provisional)}`} style={{ width: "100%", height: "auto", display: "block" }}>
        <polyline points={p.map((q, i) => `${X(i)},${Y(q.value)}`).join(" ")} fill="none" strokeWidth="2.5" style={{ stroke: "var(--k-text-5EDCCB)" }} />
        <circle cx={X(p.length - 1)} cy={Y(last.value)} r="3.5" style={{ fill: "var(--k-bg-FFC857)" }} />
        {p.map((q, i) => <circle key={q.period} cx={X(i)} cy={Y(q.value)} r="7" fill="transparent" data-tip={`${fmtPeriod(q.period, q.provisional)}: ${q.value.toFixed(1)}${q.yoy_pct != null ? ` (${pct(q.yoy_pct)} over the year)` : ""}`} />)}
      </svg>
    </>
  );
}
