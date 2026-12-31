"use client";
/* Area-name finder for a long area table (r13). Progressive enhancement: hidden until hydrated, so without JS the page keeps
   its native "Open area table" summary and every server-rendered row. Typing opens the table and hides non-matching rows
   with a scoped CSS rule on each row's data-area (rows are never removed or mutated); a polite live region gives the count. */
import { useEffect, useRef, useState } from "react";

/** A CSS string literal body: backslash and quote escaped, control characters dropped. */
const cssStr = (v: string) => v.replace(/[\u0000-\u001f\u007f]/g, "").replace(/["\\]/g, "\\$&");
const cssId = (v: string) => (typeof CSS !== "undefined" && CSS.escape ? CSS.escape(v) : v.replace(/[^a-z0-9_-]/gi, ""));

export default function AreaFinder({ tableId, total }: { tableId: string; total: number }) {
  const [ready, setReady] = useState(false);
  const [q, setQ] = useState("");
  const [shown, setShown] = useState(total);
  const id = useRef(`find-${tableId}`).current;
  useEffect(() => setReady(true), []);
  const needle = q.trim().toLowerCase();
  useEffect(() => {
    // count only (reads); the hiding is the declarative <style> below, so it survives React re-creating the row nodes
    const det = document.getElementById(tableId) as HTMLDetailsElement | null;
    if (!det) return;
    setShown(needle ? det.querySelectorAll(`tbody tr[data-area*="${cssStr(needle)}"]`).length : total);
    if (needle) det.open = true;
  }, [needle, tableId, total]);
  if (!ready) return null;
  return (
    <div data-area-finder="" style={{ display: "grid", gap: "4px", maxWidth: "360px" }}>
      <label htmlFor={id} style={{ fontSize: "13px", fontWeight: 600 }}>Find an area</label>
      {/* uncontrolled: the browser owns the text. A controlled value={q} reset native text typed while the main thread was
          busy with map work right after load ('pal' became 'al' or 'l'); state only mirrors it for the filter */}
      <input id={id} type="search" autoComplete="off" placeholder="Area name" defaultValue="" onInput={(e) => setQ(e.currentTarget.value)}
        aria-describedby={`${id}-n`} style={{ minHeight: "44px", padding: "0 12px", borderRadius: "10px", border: "1px solid var(--k-border-3A5270)", background: "var(--k-bg-0A1424)", color: "var(--k-text-EAF0F6)", font: "inherit", fontSize: "16px" }} />
      {needle && <style>{`#${cssId(tableId)} tbody tr:not([data-area*="${cssStr(needle)}"]){display:none}`}</style>}
      <span id={`${id}-n`} aria-live="polite" style={{ fontSize: "12px", color: "var(--k-text-A9B8C8)" }}>{q.trim() ? `${shown} of ${total} areas match` : `${total} areas in the table`}</span>
    </div>
  );
}
