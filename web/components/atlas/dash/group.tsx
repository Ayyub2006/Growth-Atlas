import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";

/** A titled group of panels that renders nothing when none of its panels has data (a city without that data shows no empty heading). */
/** Row-pack the panels of a 3-column grid: every row is filled to 3 (a panel that does not fit is deferred to a later row and a later one that does fit
 *  moves up; a row that cannot be filled stretches its last panel), so no group ever shows a hole or a lone half-width panel. */
export function packSpans(spans: number[]): number[] {
  const left = spans.map((sp, i) => ({ i, sp: Math.min(Math.max(sp, 1), 3) })), out: number[] = new Array(spans.length).fill(1);
  while (left.length) {
    let room = 3, last = -1;
    while (room > 0) {
      const k = left.findIndex((x) => x.sp <= room);
      if (k < 0) break;
      const [x] = left.splice(k, 1); out[x.i] = x.sp; room -= x.sp; last = x.i;
    }
    if (room > 0 && last >= 0) out[last] += room; // stretch the last panel of an unfilled row
  }
  return out;
}

export function Group({ id, label, eyebrow, title, children }: { id: string; label: string; eyebrow: string; title: string; children: ReactNode }) {
  const panels = Children.toArray(children);
  if (panels.length === 0) return null;
  const spans = packSpans(panels.map((c) => (isValidElement(c) ? Number((c.props as { span?: number }).span ?? 1) : 1)));
  children = panels.map((c, i) => (isValidElement(c) ? cloneElement(c as ReactElement<{ span?: number }>, { span: spans[i] as 1 | 2 | 3 }) : c));
  return (
    <section id={id} className="dash" aria-labelledby={label}>
      <div className="b-w">
        <header className="dash-hd">
          <span className="b-e" style={{ color: "var(--k-text-5EDCCB)" }}>{eyebrow}</span>
          <h2 id={label} className="b-h">{title}</h2>
        </header>
        <div className="dg">{children}</div>
      </div>
    </section>
  );
}
