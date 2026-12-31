import type { ReactNode } from "react";

/**
 * One analytics block: a tinted heading with a one-line takeaway, the visual, a native Table toggle (the accessible data alternative) and a
 * "Based on N" footer. Pure server markup (details/summary): no script. Source names never appear here; the footer states the measure, the
 * sample size and the observation date.
 */
export default function BlockCard({ id, tone = "teal", title, takeaway, children, table, basis, className = "" }: {
  id?: string;
  tone?: "teal" | "coral" | "amber" | "indigo" | "slate";
  title: string;
  takeaway?: string;
  children: ReactNode;
  table?: ReactNode;
  basis?: string;
  className?: string;
}) {
  return (
    <section id={id} className={`blk blk-${tone} ${className}`.trim()} aria-labelledby={id ? `${id}-h` : undefined}>
      <header className="blk-head">
        <h2 id={id ? `${id}-h` : undefined}><span className="blk-dot" aria-hidden="true" />{title}</h2>
        {table ? <details className="blk-table"><summary>Table</summary>{table}</details> : null}
      </header>
      {takeaway ? <p className="blk-take">{takeaway}</p> : null}
      <div className="blk-body">{children}</div>
      {basis ? <p className="blk-basis">{basis}</p> : null}
    </section>
  );
}
