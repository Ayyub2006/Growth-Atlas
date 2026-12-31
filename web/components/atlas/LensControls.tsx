"use client";
/* Budget Lens controls rendered inside the Area board's lens card: a typed budget (same range and step as the slider),
   a property-type switch limited to types with evidence, and the same budget compared across this area and two others. */
import { useEffect, useState } from "react";
import { BUDGET_MAX, BUDGET_MIN, clampBudget, compareRows, LENS_TYPES, parseBudget, type LensData, type LensType } from "@/lib/lens";
import { budgetLabel } from "@/lib/boards/area";

type Props = {
  budget: number; onBudget: (lakh: number) => void;
  type: LensType; avail: Record<LensType, boolean>; onType: (t: LensType) => void;
  lens: LensData | null; lensFor: { budget: number; type: LensType }; here: string; othersLabel: string;
  busy: boolean; failed: boolean; onRetry: () => void;
};

const cell = { padding: "10px 8px 10px 0", borderBottom: "1px solid var(--k-border-1A2B42)", fontSize: "13px", textAlign: "left" as const };
const btn = (on: boolean, off: boolean) => ({
  minHeight: "44px", padding: "0 14px", borderRadius: "10px", font: "600 13px var(--sans)", cursor: off ? "not-allowed" : "pointer",
  border: `1px solid ${on ? "var(--k-border-5EDCCB)" : "var(--k-border-2E4663)"}`, background: on ? "var(--k-bg-0C3A3A)" : "var(--k-bg-15263D)", color: off ? "var(--k-text-8FA1B4)" : "var(--k-text-EAF0F6)",
});

export default function LensControls({ budget, onBudget, type, avail, onType, lens, lensFor, here, othersLabel, busy, failed, onRetry }: Props) {
  const [draft, setDraft] = useState(String(budget));
  useEffect(() => setDraft(String(budget)), [budget]); // the slider moved: the field follows
  const commit = () => {
    const n = parseBudget(draft);
    if (n == null) { setDraft(String(budget)); return; } // an invalid draft is never sent; the committed amount returns
    const c = clampBudget(n);
    setDraft(String(c));
    if (c !== budget) onBudget(c);
  };
  const rows = lens ? compareRows(lens, here) : [];
  const anyType = LENS_TYPES.some((t) => avail[t.id]);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px", borderTop: "1px solid var(--k-border-22364F)", paddingTop: "14px" }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 12px" }}>
        <label htmlFor="lens-typed" style={{ fontSize: "13px", fontWeight: 600 }}>Or type a budget</label>
        <input id="lens-typed" inputMode="decimal" autoComplete="off" value={draft} aria-describedby="lens-typed-hint"
          onChange={(e) => setDraft(e.target.value)} onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } }}
          style={{ width: "110px", minHeight: "44px", padding: "0 12px", borderRadius: "10px", border: "1px solid var(--k-border-2E4663)", background: "var(--k-bg-0E1A2C)", color: "var(--k-text-FFFFFF)", font: "500 16px var(--sans)" }} />
        <span id="lens-typed-hint" style={{ fontSize: "12px", color: "inherit", opacity: 0.8 }}>in lakh (or “1.5 cr”), {BUDGET_MIN} lakh to {budgetLabel(BUDGET_MAX)}</span>
      </div>
      <div role="group" aria-label="Property type" style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
        {LENS_TYPES.map((t) => (
          <button key={t.id} type="button" aria-pressed={type === t.id} disabled={!avail[t.id]} onClick={() => onType(t.id)} style={btn(type === t.id, !avail[t.id])}>
            {t.label}{avail[t.id] ? "" : " · no data yet"}
          </button>
        ))}
      </div>
      {failed ? (
        <p role="status" style={{ margin: 0, fontSize: "13px", color: "var(--k-text-F6A183)", display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 12px" }}>
          Sizes for ₹{budgetLabel(budget)} could not be loaded.
          <button type="button" onClick={onRetry} style={btn(false, false)}>Try again</button>
        </p>
      ) : anyType && lens ? (
        <div style={{ overflowX: "auto" }} tabIndex={0} role="region" aria-label="Budget compared across areas">
          <table style={{ width: "100%", borderCollapse: "collapse", minWidth: "280px", opacity: busy ? 0.6 : 1 }} aria-busy={busy}>
            <caption style={{ textAlign: "left", fontSize: "13px", fontWeight: 700, paddingBottom: "6px" }}>₹{budgetLabel(lensFor.budget)} across areas · {LENS_TYPES.find((t) => t.id === lensFor.type)?.label.toLowerCase()}, sq ft{busy ? " · updating" : ""}</caption>
            <thead><tr><th style={{ ...cell, color: "var(--k-text-EAF0F6)" }} scope="col">Area</th><th style={{ ...cell, color: "var(--k-text-EAF0F6)" }} scope="col">Carpet</th><th style={{ ...cell, color: "var(--k-text-EAF0F6)" }} scope="col">Super built-up</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.slug} style={r.here ? { background: "var(--k-bg-0C3A3A)", color: "var(--k-text-EAF0F6)" } : undefined}>
                  <th scope="row" style={{ ...cell, fontWeight: 600 }}>{r.name}{r.here ? " (this area)" : ""}</th>
                  {r.carpet || r.superBuiltUp ? (<><td style={cell}>{r.carpet ?? "–"}</td><td style={cell}>{r.superBuiltUp ?? "–"}</td></>)
                    : <td style={{ ...cell, color: "inherit", opacity: 0.8 }} colSpan={2}>{r.wide ? `${r.wide}, measure not stated (indicative)` : "No data yet"}</td>}
                </tr>
              ))}
            </tbody>
          </table>
          <p style={{ margin: "6px 0 0", fontSize: "12px", color: "inherit", opacity: 0.8, lineHeight: 1.5 }}>
            Likely sizes from typical asking prices per square foot, not quotes. Carpet and super built-up are separate measures, never mixed. {othersLabel} areas: the city&apos;s areas with the most listings.
          </p>
        </div>
      ) : anyType ? null : <p style={{ margin: 0, fontSize: "13px", color: "inherit", opacity: 0.85 }}>No property type has enough listings here to size a budget yet.</p>}
    </div>
  );
}
