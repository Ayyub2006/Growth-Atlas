/* The compact sources block: one <details> with short lines (source, scope, coverage, definitions). Long prose lives here, not in the blocks. */
import type { ReactNode } from "react";

export default function SourcesDetails({ lines }: { lines: ReactNode[] }) {
  return (
    <details id="sources" className="b-c" style={{ minWidth: 0, scrollMarginTop: "12px" }} data-block="sources">
      <summary className="b-h" style={{ fontSize: "16px", fontWeight: 600, cursor: "pointer", minHeight: "44px", display: "flex", alignItems: "center" }}>Sources, scope and how to read this</summary>
      <ul style={{ margin: "8px 0 0", paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "13px" }}>{lines.map((l, i) => <li key={i}>{l}</li>)}</ul>
    </details>
  );
}
