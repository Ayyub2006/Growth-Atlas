import Link from "next/link";
import { inr, rupeeShort } from "@/lib/format";

export type Band = { label: string; low: number; high: number; n: number | null; tLow?: number | null; tHigh?: number | null; note?: string; wide?: boolean; href?: string };

const fmt = (unit: "inr" | "inr_month", v: number) => (unit === "inr_month" ? `₹${inr(v)}` : rupeeShort(v));

/**
 * Range bands on one shared log axis: every row is a low to high band (never a single dot), so a wide spread is visible as a long band.
 * Server-rendered HTML/CSS (no script). The same numbers are in the table alternative the block card offers.
 */
export default function BandChart({ rows, unit = "inr", tone = "teal", ariaLabel, compact = false, scaleNote }: { rows: Band[]; unit?: "inr" | "inr_month"; tone?: "teal" | "coral"; ariaLabel: string; compact?: boolean; scaleNote?: string }) {
  if (rows.length === 0) return null;
  const min = Math.min(...rows.map((r) => r.low)), max = Math.max(...rows.map((r) => r.high));
  const a = Math.log10(Math.max(min, 1)), b = Math.log10(Math.max(max, min + 1));
  const pos = (v: number) => (b === a ? 0 : ((Math.log10(Math.max(v, 1)) - a) / (b - a)) * 100);
  const decades = [1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10].filter((t) => t >= min && t <= max);
  const thinned = decades.length > 4 ? decades.filter((_, i) => i % 2 === 0) : decades;  // at most four labelled ticks so they never collide
  const raw = thinned.length >= 2 ? thinned : [min, max];
  // Never let two tick labels overlap on a narrow phone track: keep a tick only if it sits at least 30% right of the last kept one.
  const ticks: number[] = [];
  for (const t of raw) if (!ticks.length || pos(t) - pos(ticks[ticks.length - 1]) >= 30) ticks.push(t);
  const tickLabel = (v: number) => (unit === "inr_month" ? (v >= 1e5 ? `₹${+(v / 1e5).toFixed(1)}L` : `₹${+(v / 1e3).toFixed(0)}k`) : rupeeShort(v));
  return (
    <div className="bandwrap">
    <ol className={`bands bands-${tone}`} aria-label={ariaLabel}>
      {rows.map((r) => {
        const left = pos(r.low), width = Math.max(pos(r.high) - left, 2);
        const typical = r.tLow != null && r.tHigh != null;
        const tl = typical ? pos(r.tLow as number) : 0, tw = typical ? Math.max(pos(r.tHigh as number) - tl, 2) : 0;
        return (
          <li key={r.label} className="band">
            <span className="band-k">{r.href ? <Link href={r.href}>{r.label}</Link> : r.label}</span>
            <span className="band-track" aria-hidden="true">
              {typical ? (<><span className="band-whisker" style={{ left: `${left}%`, width: `${width}%` }} /><span className="band-fill" style={{ left: `${tl}%`, width: `${tw}%` }} /></>)
                : <span className={`band-fill${r.wide ? " wide" : ""}`} style={{ left: `${left}%`, width: `${width}%` }} />}
            </span>
            <span className="band-v">
              {typical ? <><strong>Typical {fmt(unit, r.tLow as number)} – {fmt(unit, r.tHigh as number)}</strong>{compact ? null : <span className="band-n"> · full range {fmt(unit, r.low)} – {fmt(unit, r.high)}</span>}</> : <>{fmt(unit, r.low)} – {fmt(unit, r.high)}</>}
              {r.n ? <span className="band-n"> · {inr(r.n)} listings</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
    <div className="band-axis" aria-hidden="true">
      <span />
      <span className="axis-track">{ticks.map((t) => <span key={t} className="tick" style={{ left: `${pos(t)}%` }}>{tickLabel(t)}</span>)}</span>
    </div>
    <p className="band-scale" data-scale-note="">{scaleNote ?? (compact ? "Log scale. Full ranges are in the blocks below." : "Log scale: each step right is ten times the price. Thick bar = typical (middle 80 percent); thin line = full observed range.")}</p>
    </div>
  );
}
