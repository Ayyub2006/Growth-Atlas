"use client";
import { Megaphone, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export type SlotKind = "strip" | "feature" | "band" | "card";

const COPY: Record<SlotKind, string> = {
  strip: "Reach people comparing this area.",
  feature: "A feature placement beside the price direction chart. Pilot advertisers are being onboarded by hand.",
  band: "A band placement between the Budget lens and the supply charts.",
  card: "A card placement beside the area facts.",
};

/**
 * A reserved house slot. It is not a paid ad: it says "Advertise here", has no brand colour or
 * thumbnail, and opens a plain explanation card (Enter or Space opens, Esc closes).
 */
export default function HouseSlot({ kind, index, settled = false }: { kind: SlotKind; index: number; settled?: boolean }) {
  const [open, setOpen] = useState(false);
  // Empty-slot compaction (phones and tablets, CSS). Slots are reserved at full size so a paid creative never shifts the page. Once the
  // page's ads have ARRIVED (`settled`) and this slot has none, it may shrink, but only while it is entirely below the viewport (so no
  // visible content moves: no layout shift). One-way: a compact slot stays compact.
  const [compact, setCompact] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!settled || compact || open) return;
    const el = root.current;
    if (el && el.getBoundingClientRect().top > window.innerHeight + 300) setCompact(true);
  }, [settled, compact, open]);
  const trigger = useRef<HTMLButtonElement>(null);
  const card = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    card.current?.querySelector<HTMLElement>("button")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const title = `house-slot-${index}`;
  return (
    <div ref={root} className={`slot slot-${kind}${compact ? " slot-compact" : ""}`} data-slot={kind} data-compact={compact ? "1" : undefined}>
      <button ref={trigger} type="button" className="house" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)}>
        <span className="hl"><Megaphone size={18} strokeWidth={1.75} aria-hidden="true" /> Advertise here</span>
        <span className="hs">Reserved space. Not a paid placement.</span>
      </button>
      {open && (
        <>
          <div className="scrim" onClick={() => { setOpen(false); trigger.current?.focus(); }} />
          <div ref={card} className="adcard" role="dialog" aria-modal="true" aria-labelledby={title}>
            <button type="button" className="iconbtn close" aria-label="Close" onClick={() => { setOpen(false); trigger.current?.focus(); }}>
              <X size={20} strokeWidth={1.75} aria-hidden="true" />
            </button>
            <h3 id={title}>Advertise here</h3>
            <p>{COPY[kind]}</p>
            <p className="sub">This space is reserved. Placements open to hand-onboarded pilot advertisers with a verified RERA or agent number. There is no booking form yet.</p>
          </div>
        </>
      )}
    </div>
  );
}
