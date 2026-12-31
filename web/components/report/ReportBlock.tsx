/* The ONE block grammar for State, City and Area pages (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md):
   title, a one-line takeaway, the visual, an optional table toggle (the accessible data) and a measure-aware basis footer (never a fake sample N).
   Board tokens only (.tpl-city .b-*); no source names other than public ones (GujRERA, RBI, NHB, Survey of India) in the footer. */
import type { ReactNode } from "react";
import { basisText, type Basis } from "@/lib/report-basis";

export const H = ({ id, children }: { id?: string; children: ReactNode }) => (
  <h2 id={id} className="b-h" style={{ fontSize: "20px", fontWeight: 600, margin: 0 }}>{children}</h2>
);

export default function ReportBlock({ id, title, takeaway, children, table, basis, className = "b-c" }: {
  id?: string; title: string; takeaway?: string; children: ReactNode; table?: ReactNode;
  /** The footer, aware of the measure (lib/report-basis.ts): matched projects / total, listing n + as-of, or source + period + coverage for an index. Required. */
  basis: Basis;
  className?: string;
}) {
  return (
    <section id={id} className={className} style={{ minWidth: 0, scrollMarginTop: "12px", flexGrow: 1 }} data-block={id ?? title}>
      <H>{title}</H>
      {takeaway && <p style={{ margin: 0, fontSize: "14px", lineHeight: 1.4 }} data-takeaway="">{takeaway}</p>}
      {children}
      {table && (
        <details data-table-toggle="">
          <summary style={{ cursor: "pointer", minHeight: "44px", display: "inline-flex", alignItems: "center", fontSize: "13px", fontWeight: 600, textDecoration: "underline" }}>Table</summary>
          <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label={`${title}, table`}>{table}</div>
        </details>
      )}
      <p className="b-src" style={{ margin: 0 }} data-basis="">{basisText(basis)}</p>
    </section>
  );
}
