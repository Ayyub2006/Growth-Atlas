"use client";
/* "All areas compared" (Nash 2026-11-27, City pilot): every area of the city in one table with the numbers side by side: flat buy typical band,
   flat rent typical band, asking listings, registered projects and how many declare a future completion. Server-rendered in project order;
   the header buttons sort it in the browser. Numbers are strings made on the server, sort keys are raw numbers. Not a ranking of quality. */
import Link from "next/link";
import { useMemo, useState } from "react";

export type AreaRow = { slug: string; name: string; buy: string | null; buyKey: number | null; rent: string | null; rentKey: number | null; listings: number | null; projects: number | null; future: number | null };
type Key = "name" | "buyKey" | "rentKey" | "listings" | "projects" | "future";
const COLS: [Key, string][] = [["name", "Area"], ["buyKey", "Flat buy · typical"], ["rentKey", "Flat rent · typical / month"], ["listings", "Buy listings"], ["projects", "Registered projects"], ["future", "Declare a future completion"]];
const num = (n: number | null) => (n == null ? "–" : n.toLocaleString("en-IN"));

export default function AreasTable({ rows, base, name, basis }: { rows: AreaRow[]; base: string; name: string; basis: string }) {
  const [key, setKey] = useState<Key>("projects");
  const [dir, setDir] = useState<1 | -1>(-1);
  const [all, setAll] = useState(false);
  const LIMIT = 20;
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const x = a[key], y = b[key];
    if (x == null && y == null) return a.name.localeCompare(b.name);
    if (x == null) return 1; // unknown always last, never as zero
    if (y == null) return -1;
    return (typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number)) * dir || a.name.localeCompare(b.name);
  }), [rows, key, dir]);
  const click = (k: Key) => { if (k === key) setDir((d) => (d === 1 ? -1 : 1)); else { setKey(k); setDir(k === "name" ? 1 : -1); } };
  return (
    <div id="areas" style={{ scrollMarginTop: "16px", display: "grid", gap: "10px" }}>
      <div><span className="b-e" style={{ color: "var(--k-text-FFC857)" }}>All areas compared</span>
        <h2 className="b-h" style={{ fontSize: "34px", fontWeight: 700, marginTop: "6px" }}>How do all {rows.length} {name} areas compare?</h2>
        <p className="b-src" style={{ margin: "6px 0 0" }}>Tap a column to sort. Unknown values are shown as a dash and always sort last. This compares figures; it does not rank quality.</p></div>
      <div className="b-c" style={{ padding: 0, overflow: "hidden" }}>
        <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label={`All ${name} areas compared (scrolls sideways on a small screen)`}>
          <table style={{ width: "100%", minWidth: "760px", borderCollapse: "collapse", fontSize: "14px", fontVariantNumeric: "tabular-nums" }}>
            <thead><tr>{COLS.map(([k, label]) => (
              <th key={k} scope="col" aria-sort={k === key ? (dir === 1 ? "ascending" : "descending") : "none"} style={{ textAlign: k === "name" ? "left" : "right", padding: 0, borderBottom: "1px solid var(--k-border-22364F)", position: k === "name" ? "sticky" : undefined, left: 0, background: "var(--k-bg-15263D)" }}>
                <button type="button" onClick={() => click(k)} style={{ all: "unset", cursor: "pointer", boxSizing: "border-box", width: "100%", minHeight: "44px", padding: "8px 12px", fontWeight: 700, fontSize: "13px", display: "flex", alignItems: "center", justifyContent: k === "name" ? "flex-start" : "flex-end", gap: "4px" }}>
                  {label}<span aria-hidden="true">{k === key ? (dir === 1 ? " ▲" : " ▼") : ""}</span>
                </button></th>))}</tr></thead>
            <tbody>{(all ? sorted : sorted.slice(0, LIMIT)).map((r) => (
              <tr key={r.slug}>
                <td style={{ position: "sticky", left: 0, background: "var(--k-bg-0E1A2C)", borderBottom: "1px solid var(--k-border-1A2B42)", padding: 0 }}>
                  <Link href={`${base}/${r.slug}`} data-area-row="" style={{ color: "inherit", display: "flex", alignItems: "center", minHeight: "44px", padding: "4px 12px", textDecoration: "underline", fontWeight: 600 }}>{r.name}</Link></td>
                <td style={{ textAlign: "right", padding: "4px 12px", verticalAlign: "middle", borderBottom: "1px solid var(--k-border-1A2B42)" }}>{r.buy ?? "–"}</td>
                <td style={{ textAlign: "right", padding: "4px 12px", verticalAlign: "middle", borderBottom: "1px solid var(--k-border-1A2B42)" }}>{r.rent ?? "–"}</td>
                <td style={{ textAlign: "right", padding: "4px 12px", verticalAlign: "middle", borderBottom: "1px solid var(--k-border-1A2B42)" }}>{num(r.listings)}</td>
                <td style={{ textAlign: "right", padding: "4px 12px", verticalAlign: "middle", borderBottom: "1px solid var(--k-border-1A2B42)" }}>{num(r.projects)}</td>
                <td style={{ textAlign: "right", padding: "4px 12px", verticalAlign: "middle", borderBottom: "1px solid var(--k-border-1A2B42)" }}>{num(r.future)}</td>
              </tr>))}</tbody>
          </table>
        </div>
        {rows.length > LIMIT && <div style={{ padding: "8px 12px" }}><button type="button" onClick={() => setAll((v) => !v)} aria-expanded={all} style={{ all: "unset", cursor: "pointer", boxSizing: "border-box", minHeight: "44px", padding: "0 18px", display: "inline-flex", alignItems: "center", borderRadius: "12px", background: "var(--k-bg-2FC4B5)", color: "var(--k-text-0A1424)", fontWeight: 700, fontSize: "14px" }}>{all ? `Show the first ${LIMIT} only` : `Show all ${rows.length} areas`}</button></div>}
        <p className="b-src" data-basis="" style={{ margin: 0, padding: "10px 12px" }}>{basis}</p>
      </div>
    </div>
  );
}
