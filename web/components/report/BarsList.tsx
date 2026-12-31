/* Horizontal bars as a list: label (optionally a link), bar, value. Colour is never the only cue: the value is printed. */
import Link from "next/link";

export type BarRow = { key: string; label: string; v: number; href?: string; hi?: boolean };

export default function BarsList({ rows, label }: { rows: BarRow[]; label: string }) {
  const max = Math.max(...rows.map((r) => r.v), 1);
  return (
    <ul aria-label={label} style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gap: "6px" }}>
      {rows.map((r) => (
        <li key={r.key} data-tip={`${r.label}: ${r.v.toLocaleString("en-IN")}`} style={{ display: "grid", gridTemplateColumns: "minmax(90px, 34%) 1fr auto", gap: "8px", alignItems: "center", fontSize: "13px" }}>
          {r.href ? <Link href={r.href} style={{ color: "inherit", textDecoration: "underline", minHeight: "24px", display: "inline-flex", alignItems: "center", fontWeight: r.hi ? 700 : 400 }}>{r.label}</Link> : <span>{r.label}</span>}
          <span aria-hidden="true" style={{ height: "12px", borderRadius: "6px", background: "var(--k-bg-1A2B42)" }}><span style={{ display: "block", height: "12px", borderRadius: "6px", width: `${Math.max(4, (r.v / max) * 100)}%`, background: r.hi ? "var(--k-bg-FFC857)" : "var(--k-bg-2FC4B5)" }} /></span>
          <span style={{ fontVariantNumeric: "tabular-nums", fontWeight: 600 }}>{r.v.toLocaleString("en-IN")}</span>
        </li>
      ))}
    </ul>
  );
}
