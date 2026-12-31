"use client";
import { useRef } from "react";

/**
 * A segmented single-choice control with the WAI-ARIA APG radio-group interaction: one Tab stop (the checked option), Arrow keys move
 * AND select (wrapping), Home/End jump to the ends, Tab leaves the group.
 */
export default function Seg<T extends string>({ label, value, items, onChange }: { label: string; value: T; items: [T, string][]; onChange: (v: T) => void }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const go = (to: number) => {
    const i = (to + items.length) % items.length;
    onChange(items[i][0]);
    refs.current[i]?.focus();
  };
  const onKey = (e: React.KeyboardEvent, i: number) => {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") go(i + 1);
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") go(i - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(items.length - 1);
    else return;
    e.preventDefault();
  };
  return (
    <div className="seg" role="radiogroup" aria-label={label}>
      {items.map(([k, t], i) => (
        <button key={k} ref={(el) => { refs.current[i] = el; }} type="button" role="radio" aria-checked={value === k} tabIndex={value === k ? 0 : -1} onClick={() => onChange(k)} onKeyDown={(e) => onKey(e, i)}>{t}</button>
      ))}
    </div>
  );
}
