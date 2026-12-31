import { inr } from "@/lib/format";

export type Slice = { label: string; n: number; tone: string };

/** A part-of-whole ring (server-rendered SVG) with a legend that carries the counts, so colour is never the only cue. */
export default function Donut({ slices, total, label, caption }: { slices: Slice[]; total?: number; label: string; caption: string }) {
  const sum = total ?? slices.reduce((a, s) => a + s.n, 0);
  if (sum <= 0) return null;
  const R = 42, C = 2 * Math.PI * R;
  let off = 0;
  return (
    <figure className="donut">
      <svg viewBox="0 0 120 120" role="img" aria-label={label}>
        <circle cx="60" cy="60" r={R} className="donut-track" />
        {slices.map((s) => {
          const len = (s.n / sum) * C;
          const el = <circle key={s.label} cx="60" cy="60" r={R} className={`donut-seg tone-${s.tone}`} strokeDasharray={`${len.toFixed(2)} ${(C - len).toFixed(2)}`} strokeDashoffset={(-off).toFixed(2)} transform="rotate(-90 60 60)" />;
          off += len;
          return el;
        })}
        <text x="60" y="58" className="donut-big">{inr(sum)}</text>
        <text x="60" y="74" className="donut-small">{caption}</text>
      </svg>
      <ul className="legend">
        {slices.map((s) => <li key={s.label}><i className={`sw tone-${s.tone}`} aria-hidden="true" />{s.label}<b>{inr(s.n)}</b><em>{Math.round((s.n / sum) * 100)}%</em></li>)}
      </ul>
    </figure>
  );
}
