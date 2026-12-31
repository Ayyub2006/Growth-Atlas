import type { ReactNode } from "react";
import { EmptyState } from "./StateDisplay";

export type ComparisonColumn<T> = {
  key: string;
  header: ReactNode;
  align?: "left" | "right";
  render: (row: T) => ReactNode;
};

export default function ComparisonTable<T extends { id: string | number; highlight?: boolean }>({
  caption,
  ariaLabel,
  columns,
  rows,
  sourceNote,
  emptyTitle = "No comparable records available",
  emptyDescription = "This comparison will appear once verified source data is available for these locations.",
  className = "",
}: {
  caption?: string;
  ariaLabel?: string;
  columns: ComparisonColumn<T>[];
  rows: T[];
  sourceNote?: ReactNode;
  emptyTitle?: string;
  emptyDescription?: string;
  className?: string;
}) {
  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} className={className} />;
  }
  return (
    <div className={`ga-table-shell ${className}`.trim()}>
      <div className="ga-table-wrap" tabIndex={0} role="region" aria-label={ariaLabel ?? caption ?? "Comparison table"}>
        <table className="ga-table">
          {caption ? <caption>{caption}</caption> : null}
          <thead>
            <tr>
              {columns.map((col, idx) => (
                <th key={col.key} scope="col" className={col.align === "right" ? "num" : undefined} data-first={idx === 0 ? "" : undefined}>
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className={row.highlight ? "ga-table-row-hi" : undefined}>
                {columns.map((col, idx) =>
                  idx === 0 ? (
                    <th key={col.key} scope="row" className={col.align === "right" ? "num" : undefined}>
                      {col.render(row)}
                    </th>
                  ) : (
                    <td key={col.key} className={col.align === "right" ? "num" : undefined}>
                      {col.render(row)}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sourceNote ? <p className="ga-table-note">{sourceNote}</p> : null}
    </div>
  );
}
