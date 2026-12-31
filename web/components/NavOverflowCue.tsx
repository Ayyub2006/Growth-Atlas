"use client";
import { usePathname } from "next/navigation";
import { useEffect } from "react";

/** The phone nav row marks itself data-more while links remain off to the right (the fade and the › cue show only then).
 *  This ran as an inline head script that set data-checked / data-more on the SERVER-rendered nav before React hydrated, so the
 *  server HTML and the client tree disagreed (React's dev build: "A tree hydrated but some attributes ... didn't match", 42 of 42
 *  home loads; ERR-017). It now runs after hydration: same markers, same CSS (nav[data-checked]:not([data-more])), same listeners. */
export default function NavOverflowCue() {
  const pathname = usePathname();
  useEffect(() => {
    const navs = () => Array.from(document.querySelectorAll<HTMLElement>(".tpl-board header nav, .site-hdr nav"));
    const mark = (n: HTMLElement) => {
      n.setAttribute("data-checked", "");
      n.toggleAttribute("data-more", n.scrollLeft + n.clientWidth < n.scrollWidth - 4);
    };
    const bound = new Map<HTMLElement, () => void>();
    const all = () => {
      for (const n of navs()) {
        mark(n);
        if (!bound.has(n)) {
          const on = () => mark(n);
          n.addEventListener("scroll", on, { passive: true });
          bound.set(n, on);
        }
      }
    };
    all();
    addEventListener("resize", all);
    addEventListener("load", all);
    return () => {
      removeEventListener("resize", all);
      removeEventListener("load", all);
      bound.forEach((on, n) => n.removeEventListener("scroll", on));
    };
  }, [pathname]); // a client-side navigation brings a new header: mark it too
  return null;
}
