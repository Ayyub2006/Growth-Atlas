"use client";
import { useEffect, useRef, useState } from "react";
import AreaBoard from "./boards/Area";
import LensControls from "@/components/atlas/LensControls";
import { budgetLabel, LENS_START, lensUrl, lensView, type AreaData } from "@/lib/boards/area";
import { clampBudget, pickType, type LensData, type LensType } from "@/lib/lens";

const PENDING = (lakh: number) => ({ lo: "…", hi: "…", superLo: "…", superHi: "…", barLeft: "0%", barWidth: "0%",
  lensNote: `Updating sizes for ₹${budgetLabel(lakh)}…` });

/** Area board with its live Budget Lens: one budget (slider or typed), one property type, this area and two others. */
export default function AreaView({ d, extra, heroLinks, rangeCards, moreCards, cityCard, olderCard }: { d: AreaData; extra?: React.ReactNode; heroLinks?: React.ReactNode; rangeCards?: React.ReactNode; moreCards?: React.ReactNode; cityCard?: React.ReactNode; olderCard?: React.ReactNode }) {
  const startType = pickType(d.lensAvail, "flat") ?? "flat";
  const [budget, setBudget] = useState(LENS_START);
  const [type, setType] = useState<LensType>(startType);
  const [lens, setLens] = useState<LensData | null>(startType === "flat" ? (d.cmp0 ?? d.lens0) : null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  // the budget and type the shown rows were computed for: the caption never labels old rows with a new choice
  const [lensFor, setLensFor] = useState<{ budget: number; type: LensType }>({ budget: LENS_START, type: startType });
  const t = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (budget === LENS_START && type === "flat" && d.cmp0 && retry === 0) { setLens(d.cmp0); setLensFor({ budget, type }); setBusy(false); setFailed(false); return; }
    const ctl = new AbortController();
    if (t.current) clearTimeout(t.current);
    setBusy(true);
    t.current = setTimeout(() => {
      // a stale answer cannot land: the next change aborts this request
      fetch(`/api/v1${lensUrl(budget, d.compareSlugs, d.citySlug, type)}`, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`lens HTTP ${r.status}`))))
        .then((j: LensData) => { setLens(j); setLensFor({ budget, type }); setFailed(false); setBusy(false); })
        .catch(() => {
          if (ctl.signal.aborted) return; // superseded by a newer change: that request owns the state
          setLens(null); setFailed(true); setBusy(false); // a real failure: old rows are not shown as the new budget
        });
    }, 250);
    return () => { ctl.abort(); if (t.current) clearTimeout(t.current); };
  }, [budget, type, retry, d.compareSlugs, d.citySlug, d.cmp0]);
  const pending = !failed && (busy || lensFor.budget !== budget || lensFor.type !== type);
  const controls = (
    <LensControls budget={budget} onBudget={setBudget} type={type} avail={d.lensAvail} onType={setType}
      lens={lens} lensFor={lensFor} here={d.slug} othersLabel={d.nbLabel} busy={busy} failed={failed} onRetry={() => setRetry((n) => n + 1)} />
  );
  const v = {
    ...d, budget, budgetLabel: budgetLabel(budget), lensExtra: controls,
    setBudget: (e: React.ChangeEvent<HTMLInputElement>) => setBudget(clampBudget(Number(e.target.value))),
    // the size boxes sit under the CURRENT budget label: while their data belongs to another budget or type they say so
    ...(pending ? PENDING(budget) : lensView(lens, d.slug)),
    ...(failed ? { lensNote: "Sizes could not be loaded for this budget. Try again below." } : {}),
  };
  return <div className="tpl-board tpl-area"><AreaBoard v={{ ...v, extra, heroLinks, rangeCards, moreCards, cityCard, olderCard }} /></div>;
}
