"use client";
/* One tooltip for every chart (Nash 2026-11-27: "when we hover the mouse on the charts they should reflect the numbers or milestones").
   Any element with data-tip="..." shows that text next to the pointer (hover), on keyboard focus, and for a moment after a tap.
   Event delegation on the document: works for HTML and SVG, needs no per-chart wiring, and nothing is rendered until a chart is touched.
   The same numbers are always printed on the page and in the chart's table, so this is an aid, never the only place a figure lives. */
import { useEffect } from "react";

export default function ChartTips() {
  useEffect(() => {
    const tip = document.createElement("div");
    tip.className = "chart-tip"; tip.setAttribute("role", "tooltip"); tip.hidden = true;
    document.body.appendChild(tip);
    let hideTimer: ReturnType<typeof setTimeout> | null = null, lastType = "mouse";
    const target = (e: Event) => (e.target instanceof Element ? e.target.closest<HTMLElement | SVGElement>("[data-tip]") : null);
    const place = (x: number, y: number) => {
      const r = tip.getBoundingClientRect(), pad = 8;
      let left = x + 14, top = y - r.height - 12;
      if (left + r.width > window.innerWidth - pad) left = x - r.width - 14;
      left = Math.max(pad, Math.min(left, window.innerWidth - r.width - pad));
      if (top < pad) top = y + 18;
      tip.style.left = `${left}px`; tip.style.top = `${top}px`;
    };
    const show = (el: Element, x: number, y: number) => { tip.textContent = el.getAttribute("data-tip") ?? ""; tip.hidden = false; place(x, y); };
    const hide = () => { tip.hidden = true; if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; } };
    const over = (e: PointerEvent) => { lastType = e.pointerType; const el = target(e); if (!el) return hide(); show(el, e.clientX, e.clientY); if (e.pointerType === "touch") { if (hideTimer) clearTimeout(hideTimer); hideTimer = setTimeout(hide, 2600); } };
    const move = (e: PointerEvent) => { if (!tip.hidden && e.pointerType !== "touch") { const el = target(e); if (el) { if (tip.textContent !== el.getAttribute("data-tip")) tip.textContent = el.getAttribute("data-tip") ?? ""; place(e.clientX, e.clientY); } else hide(); } };
    const focus = (e: FocusEvent) => { const el = target(e); if (el) { const b = el.getBoundingClientRect(); show(el, b.left + b.width / 2, b.top); } };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") hide(); };
    document.addEventListener("pointerover", over); document.addEventListener("pointermove", move); document.addEventListener("pointerleave", hide, true);
    document.addEventListener("focusin", focus); document.addEventListener("focusout", hide); document.addEventListener("keydown", key); const onScroll = () => { if (lastType === "touch") hide(); }; window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      document.removeEventListener("pointerover", over); document.removeEventListener("pointermove", move); document.removeEventListener("pointerleave", hide, true);
      document.removeEventListener("focusin", focus); document.removeEventListener("focusout", hide); document.removeEventListener("keydown", key); window.removeEventListener("scroll", onScroll);
      tip.remove();
    };
  }, []);
  return null;
}
