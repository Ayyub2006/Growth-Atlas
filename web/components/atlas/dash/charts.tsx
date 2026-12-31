/* Chart primitives for the city data wall. Server-rendered SVG/HTML, no chart library, no client JS. Every mark carries its number
   (printed or in data-tip), every chart has an aria-label that states the values, and colours are board tokens (light and dark). */
import type { ReactNode } from "react";
import { inr } from "@/lib/format";

export const C = {
  teal: "var(--k-bg-2FC4B5)", deep: "var(--k-bg-23807F)", amber: "var(--k-bg-FFC857)", coral: "var(--k-bg-F0825A)",
  indigo: "var(--k-bg-4B4FC9)", slate: "var(--k-bg-5B7389)", grid: "var(--k-stroke-1E3149)", ink: "var(--k-text-A9B8C8)", strong: "var(--k-text-EAF0F6)",
} as const;

/** A titled panel: one-sentence takeaway first (the number a reader should leave with), then the chart, then a one-line source. */
export function Panel({ id, title, takeaway, source, span = 1, children }: { id?: string; title: string; takeaway?: ReactNode; source: string; span?: 1 | 2 | 3; children: ReactNode }) {
  return (
    <section id={id} className={`dp dp-${span}`} aria-label={title}>
      <h3 className="dp-h">{title}</h3>
      {takeaway ? <p className="dp-t">{takeaway}</p> : null}
      <div className="dp-b">{children}</div>
      <p className="dp-s">{source}</p>
    </section>
  );
}

export function Spark({ pts, color = C.teal, label }: { pts: number[]; color?: string; label: string }) {
  if (pts.length < 2) return null;
  const lo = Math.min(...pts), hi = Math.max(...pts), W = 96, H = 28;
  const X = (i: number) => 2 + (i / (pts.length - 1)) * (W - 4), Y = (v: number) => H - 3 - ((v - lo) / (hi - lo || 1)) * (H - 6);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label} className="dk-spark">
      <polyline points={pts.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={X(pts.length - 1)} cy={Y(pts[pts.length - 1])} r="3" fill={color} />
    </svg>
  );
}

export type HRow = { label: string; v: number; text: string; href?: string; color?: string; sub?: string };
/** Horizontal bars, the value printed at the bar end. */
export function HBars({ rows, label, color = C.teal }: { rows: HRow[]; label: string; color?: string }) {
  const max = Math.max(1e-9, ...rows.map((r) => r.v));
  return (
    <ol className="hb" aria-label={label}>
      {rows.map((r) => (
        <li key={r.label} data-tip={`${r.label}: ${r.text}${r.sub ? ` · ${r.sub}` : ""}`}>
          <span className="hb-k">{r.href ? <a href={r.href}>{r.label}</a> : r.label}</span>
          <span className="hb-t"><i style={{ width: `${Math.max(1.5, (r.v / max) * 100)}%`, background: r.color ?? color }} /></span>
          <b className="hb-v">{r.text}</b>
        </li>
      ))}
    </ol>
  );
}

export type RRow = { label: string; lo: number; hi: number; href?: string; lowText: string; highText: string; n?: number };
/** Floating range bars on one shared axis (typical low to typical high), both ends printed. */
export function RangeBars({ rows, label, color = C.teal, axis }: { rows: RRow[]; label: string; color?: string; axis: { max: number; ticks: { v: number; text: string }[] } }) {
  const P = (v: number) => `${Math.max(0, Math.min(100, (v / axis.max) * 100))}%`;
  return (
    <div className="rb" role="group" aria-label={label}>
      <div className="rb-ax" aria-hidden="true">{axis.ticks.map((t) => <span key={t.v} style={{ left: P(t.v) }}>{t.text}</span>)}</div>
      {rows.map((r) => (
        <div key={r.label + r.lowText} className="rb-r" data-tip={`${r.label}: ${r.lowText} to ${r.highText}${r.n ? ` · ${inr(r.n)} listings` : ""}`}>
          <span className="hb-k">{r.href ? <a href={r.href}>{r.label}</a> : r.label}</span>
          <span className="rb-t">
            {axis.ticks.map((t) => <u key={t.v} style={{ left: P(t.v) }} />)}
            <i style={{ left: P(r.lo), width: `calc(${P(r.hi)} - ${P(r.lo)})`, background: color }} />
          </span>
          <b className="hb-v">{r.lowText} – {r.highText}</b>
        </div>
      ))}
    </div>
  );
}

export type Col = { label: string; v: number; hi?: boolean };
/** Vertical columns with the count printed above each. */
export function Cols({ cols, label, color = C.teal, hiColor = C.coral, wide = false }: { cols: Col[]; label: string; color?: string; hiColor?: string; wide?: boolean }) {
  const n = cols.length, W = wide ? 740 : 360, H = wide ? 190 : 150, top = 16, base = H - 22, gap = wide ? 8 : 4, bw = (W - 8) / n - gap;
  const max = Math.max(1, ...cols.map((c) => c.v));
  const every = !wide && n > 24 ? 4 : !wide && n > 14 ? 2 : 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="dk-svg" role="img" aria-label={`${label}: ${cols.map((c) => `${c.label} ${inr(c.v)}`).join(", ")}`}>
      <line x1="4" x2={W - 4} y1={base} y2={base} stroke={C.grid} />
      {cols.map((c, i) => {
        const h = Math.max(1.5, (c.v / max) * (base - top - 8)), x = 4 + i * (bw + gap);
        return (
          <g key={c.label} data-tip={`${c.label}: ${inr(c.v)}`}>
            <rect x={x} y={base - h} width={bw} height={h} rx="1.5" fill={c.hi ? hiColor : color} />
            {wide || n <= 14 || i === n - 1 || i % every === 0 ? <text x={x + bw / 2} y={base - h - 3} textAnchor="middle" fontSize={wide ? 11 : 10} fontWeight="600" fill={C.strong}>{inr(c.v)}</text> : null}
            {i % every === 0 ? <text x={x + bw / 2} y={H - 7} textAnchor="middle" fontSize={wide ? 11 : 10} fill={C.ink}>{!wide && n > 14 ? c.label.slice(2) : c.label}</text> : null}
          </g>
        );
      })}
    </svg>
  );
}

/** Wide columns on desktop, the compact variant on phones (a 740-wide drawing scaled into 340px would print 5px labels). */
export function WideCols(props: Parameters<typeof Cols>[0]) {
  return (<><div className="cw-d"><Cols {...props} wide /></div><div className="cw-m"><Cols {...props} /></div></>);
}

export type Line = { name: string; color: string; pts: { x: string; v: number }[]; fmt?: (v: number) => string };
/** One or more lines on a shared category axis; first, last, high and low are printed. */
export function Lines(props: { series: Line[]; label: string; xs?: string[]; wide?: boolean }) {
  // Both drawings are in the page; a container query on the panel (app/dash.css) shows the wide one when the panel is wide, so the text is the same size
  // in a single panel, a stretched panel and a double panel, on any screen.
  return (<><div className="ln-n"><LinesSvg {...props} wide={false} /></div><div className="ln-w"><LinesSvg {...props} wide /></div></>);
}
function LinesSvg({ series, label, xs, wide = false }: { series: Line[]; label: string; xs?: string[]; wide?: boolean }) {
  const multi = series.filter((s) => s.pts.length > 0).length > 1;
  const W = wide ? 740 : 360, H = wide ? 210 : 170, l = 8, r = 46, t = multi ? 30 : 16, b = 22; // wide: a double-width panel draws at the same text size as a single one
  const s0 = series.find((s) => s.pts.length > 1);
  if (!s0) return null;
  const cats = xs ?? s0.pts.map((p) => p.x); // the shared category axis: every point is placed by its label, so series of different length still line up
  const all = series.flatMap((s) => s.pts.map((p) => p.v)), lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * 0.12 || 1;
  const n = cats.length;
  const X = (i: number) => l + (i / (n - 1)) * (W - l - r), Y = (v: number) => t + (1 - (v - (lo - pad)) / (hi - lo + 2 * pad)) * (H - t - b);
  const idx = (x: string) => cats.indexOf(x);
  let lx = l;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="dk-svg" role="img" aria-label={`${label}: ${series.map((s) => `${s.name} ${s.pts.map((p) => `${p.x} ${p.v}`).join(", ")}`).join("; ")}`}>
      {multi ? series.map((s) => { const x = lx; lx += 14 + s.name.length * 5.4; return <g key={"lg" + s.name}><rect x={x} y={5} width="8" height="8" rx="2" fill={s.color} /><text x={x + 12} y={13} fontSize="10" fill={C.ink}>{s.name}</text></g>; }) : null}
      {[0, 1, 2].map((k) => { const y = t + (k / 2) * (H - t - b), v = hi + pad - (k / 2) * (hi - lo + 2 * pad); return <g key={k}><line x1={l} x2={W - r} y1={y} y2={y} stroke={C.grid} /><text x={l} y={y - 3} fontSize="10" fill={C.ink}>{(s0.fmt ?? ((n: number) => n.toFixed(0)))(v)}</text></g>; })}
      {series.map((s) => {
        const f = s.fmt ?? ((v: number) => v.toFixed(1));
        const pts = s.pts.filter((p) => idx(p.x) >= 0);
        if (!pts.length) return null;
        const last = pts[pts.length - 1], first = pts[0];
        const hiP = pts.reduce((a, p) => (p.v > a.v ? p : a)), loP = pts.reduce((a, p) => (p.v < a.v ? p : a));
        const xy = (p: { x: string; v: number }) => `${X(idx(p.x)).toFixed(1)},${Y(p.v).toFixed(1)}`;
        return (
          <g key={s.name}>
            <polygon points={`${X(idx(first.x))},${H - b} ${pts.map(xy).join(" ")} ${X(idx(last.x))},${H - b}`} fill={s.color} opacity="0.12" />
            <polyline points={pts.map(xy).join(" ")} fill="none" stroke={s.color} strokeWidth="2.4" strokeLinejoin="round" />
            {pts.map((p) => <circle key={p.x} cx={X(idx(p.x))} cy={Y(p.v)} r="6" fill="transparent" data-tip={`${s.name}, ${p.x}: ${f(p.v)}`}><title>{`${p.x}: ${f(p.v)}`}</title></circle>)}
            <circle cx={X(idx(last.x))} cy={Y(last.v)} r="3.6" fill={s.color} />
            <text x={X(idx(last.x)) + 6} y={Y(last.v) + 3} fontSize="10" fontWeight="700" fill={C.strong}>{f(last.v)}</text>
            {hiP !== last ? <text x={X(idx(hiP.x))} y={Y(hiP.v) - 6} textAnchor="middle" fontSize="10" fill={C.ink}>{f(hiP.v)}</text> : null}
            {loP !== first && loP !== last ? <text x={X(idx(loP.x))} y={Y(loP.v) + 12} textAnchor="middle" fontSize="10" fill={C.ink}>{f(loP.v)}</text> : null}
          </g>
        );
      })}
      <text x={l} y={H - 6} fontSize="10" fill={C.ink}>{cats[0]}</text>
      <text x={W - r} y={H - 6} textAnchor="end" fontSize="10" fill={C.ink}>{cats[n - 1]}</text>
    </svg>
  );
}

export type Dot = { label: string; x: number; y: number; r: number; href?: string; tip: string; show?: boolean };
/** Scatter with sized dots, labelled outliers and optional guide rays (y = k·x). */
export function Scatter({ dots, label, xTitle, yTitle, xTicks, yTicks, rays }: {
  dots: Dot[]; label: string; xTitle: string; yTitle: string; xTicks: { v: number; text: string }[]; yTicks: { v: number; text: string }[]; rays?: { k: number; text: string }[];
}) {
  const W = 360, H = 250, l = 56, r = 10, t = 10, b = 32;
  const xm = Math.max(...xTicks.map((x) => x.v)), ym = Math.max(...yTicks.map((y) => y.v));
  const X = (v: number) => l + (Math.min(v, xm) / xm) * (W - l - r), Y = (v: number) => H - b - (Math.min(v, ym) / ym) * (H - t - b);
  const rm = Math.max(...dots.map((d) => d.r), 1);
  // Label collisions: place the labels of the biggest dots first and drop any label whose box would overlap one already placed (its tooltip stays).
  const boxes: { x0: number; x1: number; y0: number; y1: number }[] = [];
  const placed = new Set<string>();
  for (const d of [...dots].filter((q) => q.show).sort((a, b) => b.r - a.r)) {
    const w = d.label.length * 6, flip = X(d.x) + 7 + w > W - r + 4, x0 = flip ? X(d.x) - 7 - w : X(d.x) + 7, y = Y(d.y);
    const box = { x0, x1: x0 + w, y0: y - 8, y1: y + 5 };
    if (boxes.some((q) => box.x0 < q.x1 + 2 && box.x1 > q.x0 - 2 && box.y0 < q.y1 && box.y1 > q.y0)) continue;
    boxes.push(box); placed.add(d.label);
  }
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="dk-svg dk-sc" role="img" aria-label={`${label}: ${dots.map((d) => d.tip).join("; ")}`}>
      {yTicks.map((y) => <g key={y.v}><line x1={l} x2={W - r} y1={Y(y.v)} y2={Y(y.v)} stroke={C.grid} /><text x={l - 4} y={Y(y.v) + 3} textAnchor="end" fontSize="10" fill={C.ink}>{y.text}</text></g>)}
      {xTicks.map((x) => <text key={x.v} x={X(x.v)} y={H - b + 12} textAnchor="middle" fontSize="10" fill={C.ink}>{x.text}</text>)}
      {(rays ?? []).map((ry) => { const x2 = Math.min(xm, ym / ry.k); return <g key={ry.text}><line x1={X(0)} y1={Y(0)} x2={X(x2)} y2={Y(x2 * ry.k)} stroke={C.slate} strokeDasharray="3 3" opacity="0.7" /><text x={X(x2) - 2} y={Y(x2 * ry.k) - 4} textAnchor="end" fontSize="10" fill={C.ink}>{ry.text}</text></g>; })}
      {dots.map((d) => (
        <g key={d.label} data-tip={d.tip}>
          <circle cx={X(d.x)} cy={Y(d.y)} r={4 + (d.r / rm) * 7} fill={C.teal} fillOpacity="0.55" stroke={C.deep} strokeWidth="1.2" />
          {d.show && placed.has(d.label) ? <text x={X(d.x) + (X(d.x) + 7 + d.label.length * 6 > W - r + 4 ? -7 : 7)} textAnchor={X(d.x) + 7 + d.label.length * 6 > W - r + 4 ? "end" : "start"} y={Y(d.y) + 3} fontSize="10" fontWeight="600" fill={C.strong} stroke="var(--k-bg-111F33)" strokeWidth="3" paintOrder="stroke">{d.label}</text> : null}
        </g>
      ))}
      <text x={(l + W - r) / 2} y={H - 4} textAnchor="middle" fontSize="10" fill={C.ink}>{xTitle}</text>
      <text x="9" y={(t + H - b) / 2} textAnchor="middle" fontSize="10" fill={C.ink} transform={`rotate(-90 9 ${(t + H - b) / 2})`}>{yTitle}</text>
    </svg>
  );
}

export type Seg = { label: string; v: number; color: string };
/** Ring with the total in the middle and a legend that prints every count and share (colour is never the only cue). */
export function Ring({ segs, centre, caption, label }: { segs: Seg[]; centre: string; caption: string; label: string }) {
  const sum = segs.reduce((a, s) => a + s.v, 0);
  if (sum <= 0) return null;
  const R = 40, Cc = 2 * Math.PI * R;
  let off = 0;
  return (
    <figure className="rg">
      <svg viewBox="0 0 110 110" role="img" aria-label={`${label}: ${segs.map((s) => `${s.label} ${inr(s.v)}`).join(", ")}`}>
        <circle cx="55" cy="55" r={R} fill="none" stroke={C.grid} strokeWidth="16" />
        {segs.filter((s) => s.v > 0).map((s) => {
          const len = (s.v / sum) * Cc, el = <circle key={s.label} cx="55" cy="55" r={R} fill="none" stroke={s.color} strokeWidth="16" strokeDasharray={`${len.toFixed(2)} ${(Cc - len).toFixed(2)}`} strokeDashoffset={(-off).toFixed(2)} transform="rotate(-90 55 55)" data-tip={`${s.label}: ${inr(s.v)} (${((s.v / sum) * 100).toFixed(1)}%)`} />;
          off += len;
          return el;
        })}
        <text x="55" y="54" textAnchor="middle" fontSize={centre.length > 6 ? 12 : 15} fontWeight="700" fill={C.strong}>{centre}</text>
        <text x="55" y="68" textAnchor="middle" fontSize="9" fill={C.ink}>{caption}</text>
      </svg>
      <ul className="rg-l">{segs.map((s) => <li key={s.label}><i style={{ background: s.color }} aria-hidden="true" />{s.label}<b>{inr(s.v)}</b><em>{((s.v / sum) * 100).toFixed(s.v / sum < 0.1 ? 1 : 0)}%</em></li>)}</ul>
    </figure>
  );
}
