"use client";
import { useEffect, useRef, useState, type HTMLAttributes } from "react";

/**
 * The side card. On wide screens its height is capped (CSS #side), so a long list scrolls inside it: then it is a keyboard-focusable,
 * labelled region (Tab, then arrow/Page keys scroll it) and shows a visible "more below" cue until the end is reached. On narrow screens
 * the card grows with the page and none of this applies.
 */
export default function ScrollRegion({ label, children, ...rest }: { label: string } & HTMLAttributes<HTMLDivElement>) {
  const ref = useRef<HTMLDivElement>(null);
  const [state, setState] = useState({ scrollable: false, more: false });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const scrollable = el.scrollHeight - el.clientHeight > 4;
      setState((s) => {
        const next = { scrollable, more: scrollable && el.scrollHeight - el.scrollTop - el.clientHeight > 8 };
        return s.scrollable === next.scrollable && s.more === next.more ? s : next;
      });
    };
    measure();
    el.addEventListener("scroll", measure, { passive: true });
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    for (const c of Array.from(el.children)) ro.observe(c);
    return () => { el.removeEventListener("scroll", measure); ro.disconnect(); };
  }, [children]);
  return (
    <div {...rest} ref={ref} className="card" id="side" role={state.scrollable ? "region" : undefined} aria-label={state.scrollable ? label : undefined} tabIndex={state.scrollable ? 0 : undefined} data-more={state.more ? "1" : "0"}>
      {children}
      {state.more && <p className="scrollcue" aria-hidden="true">Scroll for more</p>}
    </div>
  );
}
