import { inr } from "@/lib/format";

export type Col = { label: string; n: number; hi?: boolean };

/** Vertical count columns (server-rendered HTML/CSS) with the count printed on each column; the table alternative sits in the block card. */
export default function Columns({ cols, label, tone = "teal" }: { cols: Col[]; label: string; tone?: string }) {
  const max = Math.max(1, ...cols.map((c) => c.n));
  return (
    <div className={`cols cols-${tone}`} role="img" aria-label={label}>
      {cols.map((c) => (
        <div key={c.label} className={`col${c.hi ? " hi" : ""}`}>
          <span className="col-n">{inr(c.n)}</span>
          <span className="col-bar" style={{ height: `${Math.max(3, (c.n / max) * 100)}%` }} />
          <span className="col-k">{c.label}</span>
        </div>
      ))}
    </div>
  );
}
