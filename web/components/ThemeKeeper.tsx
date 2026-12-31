"use client";
/* Keeps <html data-theme> set (ERR-007 follow-up): the init script sets it before paint, but a client re-render of the
   document root can drop attributes the server did not render. If it goes missing, restore the saved theme or light. */
import { useEffect } from "react";
import { syncColorSchemeMeta } from "@/lib/color-scheme-meta";

export default function ThemeKeeper() {
  useEffect(() => {
    const root = document.documentElement;
    const apply = () => {
      if (root.dataset.theme === "dark" || root.dataset.theme === "light") { syncColorSchemeMeta(root.dataset.theme); return; }
      let t = "light";
      try { const s = localStorage.getItem("ra-theme"); if (s === "dark" || s === "light") t = s; } catch { /* storage blocked */ }
      root.dataset.theme = t;
      syncColorSchemeMeta(t === "dark" ? "dark" : "light");
    };
    apply();
    const mo = new MutationObserver(apply);
    mo.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);
  return null;
}
