/* Card 3: house prices vs inflation. RBI all-India house price index (base 2022-23 = 100) against MoSPI CPI (general,
   all India, combined; base 2012 re-based to FY2022-23 = 100 from fiscal-quarter means), on one scale, common quarters only. */
type Q = { period: string; as_of: string; value: number };
import { ads } from "@/lib/boards/common";

export type InflationData = { hpi: Q[]; cpi: Q[]; real: { period: string; hpiYoy: number; cpiYoy: number } | null; cpiFetched: string };

const A = ads("India");

export default function PricesVsInflation({ d }: { d: InflationData }) {
  const common = d.hpi.filter((h) => d.cpi.some((c) => c.as_of === h.as_of));
  if (common.length < 2) return null;
  const cpi = common.map((h) => d.cpi.find((c) => c.as_of === h.as_of)!);
  const all = [...common, ...cpi].map((p) => p.value), lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const W = 560, H = 150, X = (i: number) => (i / (common.length - 1)) * W, Y = (v: number) => H - ((v - lo) / span) * H;
  const line = (ps: Q[]) => ps.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(p.value).toFixed(1)}`).join("");
  const gap = d.real ? d.real.hpiYoy - d.real.cpiYoy : null;
  return (
    <div className="b-c" data-card="inflation" style={{ flex: "1 1 min(100%, 420px)", minWidth: 0 }}>
      <div className="b-h" style={{ fontSize: "20px" }}>House prices against inflation</div>
      <p className="b-src" style={{ margin: 0 }}>Both re-based to 2022-23 = 100. Teal: RBI all-India house price index, which covers its 18 tracked cities (registered sales), not all Indian housing. Grey: consumer prices for the whole consumer basket (CPI, all India, MoSPI).</p>
      {d.real && gap != null && (
        <p style={{ margin: 0, fontSize: "15px" }}>In {d.real.period}, house prices were {d.real.hpiYoy >= 0 ? "up" : "down"} <b>{Math.abs(d.real.hpiYoy).toFixed(1)}%</b> on a year earlier and consumer prices <b>{d.real.cpiYoy.toFixed(1)}%</b>: homes {gap >= 0 ? "gained" : "lost"} about <b>{Math.abs(gap).toFixed(1)} points</b> in real terms.</p>
      )}
      <svg viewBox={`-4 -6 ${W + 8} ${H + 12}`} role="img" aria-label={`House price index and CPI, ${common[0].period} to ${common.at(-1)!.period}`} style={{ width: "100%", height: "auto" }}>
        <line x1="0" x2={W} y1={Y(100)} y2={Y(100)} style={{ stroke: "var(--k-border-22364F)" }} strokeDasharray="4 4" />
        <path d={line(cpi)} fill="none" style={{ stroke: "var(--k-text-8FA1B4)" }} strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
        <path d={line(common)} fill="none" stroke="#2FC4B5" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
        {common.map((h, i) => <circle key={h.as_of} cx={X(i)} cy={Math.min(Y(h.value), Y(cpi[i].value))} r="9" fill="transparent" tabIndex={0} data-tip={`${h.period}: house price index ${h.value.toFixed(1)}, consumer prices ${cpi[i].value.toFixed(1)} (2022-23 = 100)`} />)}
      </svg>
      <p className="b-src" style={{ margin: 0 }}>{common[0].period} to {common.at(-1)!.period} (CPI 2012 series ends Dec 2025; fetched {d.cpiFetched}) · dashed line = 100</p>
      <aside className="b-ad" aria-label="Advertisement" data-ad="inflation-card" style={{ alignSelf: "stretch", minHeight: "220px", border: "1px dashed var(--k-border-3A5270)", borderRadius: "16px", background: "var(--k-bg-0E1A2C)", padding: "16px" }}><span className="b-adl" style={{ alignSelf: "center" }}>{A.label}</span><b style={{ color: "var(--k-text-EAF0F6)" }}>{A.A1.t}</b><span>{A.A1.b}</span></aside>
    </div>
  );
}
