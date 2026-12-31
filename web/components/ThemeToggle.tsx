"use client";
import { syncColorSchemeMeta } from "@/lib/color-scheme-meta";

export default function ThemeToggle() {
  const flip = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    const next = dark ? "light" : "dark";
    root.dataset.theme = next;
    syncColorSchemeMeta(next);
    try {
      localStorage.setItem("ra-theme", next);
    } catch {
      /* storage blocked: the theme still applies for this page */
    }
  };
  return (
    <button className="iconbtn" id="themebtn" type="button" onClick={flip} aria-label="Switch colour theme" title="Switch colour theme">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    </button>
  );
}
