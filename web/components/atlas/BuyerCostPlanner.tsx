"use client";
/* Card 8 planner: the buyer types each amount from the official form / Jantri service; we only add them up.
   No prefilled or guessed values. Without JavaScript the fields stay usable as a checklist and a note says so. */
import { useEffect, useRef, useState } from "react";
import { type CostField, parseRupees, upfrontTotal } from "@/lib/buyer-cost";
import { inr } from "@/lib/format";

const FIELDS: [CostField, string, string, string][] = [ // key, label, hint, placeholder (never an example amount)
  ["price", "Agreed price", "from your sale deed", "Amount in your deed"],
  ["stamp", "Stamp duty", "the amount on the official form", "Enter official amount"],
  ["registration", "Registration fee", "the amount on the official form", "Enter official amount"],
  ["other", "Other upfront charges (optional)", "e.g. legal or society charges you were quoted", "Optional amount"],
];

export default function BuyerCostPlanner() {
  const [v, setV] = useState<Record<CostField, string>>({ price: "", stamp: "", registration: "", other: "" });
  const [ready, setReady] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => { // adopt anything typed before hydration (React would otherwise reset those inputs), then say we are live
    const el = form.current;
    if (el) setV((p) => Object.fromEntries(FIELDS.map(([k]) => [k, (el.elements.namedItem(k) as HTMLInputElement | null)?.value ?? p[k]])) as Record<CostField, string>);
    setReady(true);
  }, []);
  const [focus, setFocus] = useState<CostField | null>(null);
  const t = upfrontTotal(v, focus);
  const name = Object.fromEntries(FIELDS.map(([k, l]) => [k, l.replace(" (optional)", "")]));
  return (
    <form ref={form} data-planner="" data-ready={ready ? "" : undefined} onSubmit={(e) => e.preventDefault()} style={{ display: "grid", gap: "10px" }} aria-label="Upfront cost planner">
      <p style={{ margin: 0, fontSize: "14px" }}><b>Plan your upfront cash.</b> Type each amount yourself; we add them up and never fill in a rate.</p>
      {FIELDS.map(([k, label, hint, ph]) => (
        <label key={k} style={{ display: "grid", gap: "4px", fontSize: "13px" }}>
          <span>{label} <span style={{ color: "var(--k-text-A9B8C8)" }}>(you enter, ₹): {hint}</span></span>
          <input name={k} inputMode="numeric" autoComplete="off" placeholder={ph} value={v[k]}
            onChange={(e) => { const val = e.target.value; setV((p) => ({ ...p, [k]: val })); }}
            onFocus={() => setFocus(k)} onBlur={() => setFocus((f) => (f === k ? null : f))}
            aria-invalid={t.invalid.includes(k)}
            style={{ minHeight: "44px", padding: "0 12px", borderRadius: "10px", border: "1px solid var(--k-border-22364F)", background: "var(--k-bg-0E1A2C)", color: "var(--k-text-EAF0F6)", font: "inherit", fontSize: "16px" }} />
        </label>
      ))}
      <output aria-live="polite" style={{ display: "grid", gap: "4px", padding: "12px", borderRadius: "12px", background: "var(--k-bg-15263D)", fontSize: "14px" }}>
        {t.invalid.length ? <span data-planner-invalid="" style={{ color: "var(--k-text-F6A183)" }}>Check {t.invalid.map((k) => name[k].toLowerCase()).join(", ")}: use digits like 12,300. No total until every amount you entered reads as a number.</span>
          : t.overflow ? <span>Those amounts are too large to add up exactly. Check for an extra digit.</span> : t.total === null ? <span data-planner-pending={t.pending.length ? "" : undefined}>{t.pending.length ? `Still typing ${t.pending.map((k) => name[k].toLowerCase()).join(", ")}; it is not added yet.` : "Enter amounts to see your upfront total."}</span> : <>
          <span className="b-h" style={{ fontSize: "22px" }}>₹{inr(t.total)} {t.pending.length ? "so far" : "upfront"}</span>
          {t.pending.length > 0 && <span data-planner-pending="">Still typing {t.pending.map((k) => name[k].toLowerCase()).join(", ")}; it is not added yet.</span>}
          <span>{t.parts.map(([k, n]) => `${name[k]} ₹${inr(n)}`).join(" + ")}</span>
          {t.missing.length > 0 && <span style={{ color: "var(--k-text-F6A183)" }}>Still to enter: {t.missing.map((k) => name[k].toLowerCase()).join(", ")}.</span>}
        </>}
      </output>
      <noscript><p className="b-src" style={{ margin: 0 }}>Adding up needs JavaScript; the fields still work as a checklist.</p></noscript>
    </form>
  );
}
