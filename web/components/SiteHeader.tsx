"use client";
/* The ONE site header. Board pages (.tpl-board) render their own copy inside the board (same markup, same classes); every other page gets
   this one from the root layout. It steps aside (CSS first, then removed from the DOM after hydration) whenever a board is on the page,
   so a page never carries two headers or two #themebtn. Same nav links as the board header; only existing routes. */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import SearchBox from "./SearchBox";
import ThemeToggle from "./ThemeToggle";
import { activeNav, type NavKey } from "./site-nav";

type Props = { links: { main: string; area: string }; nav: { states: string; cities: string; areas: string }; pill: string };

export default function SiteHeader({ links, nav, pill }: Props) {
  const pathname = usePathname();
  const [board, setBoard] = useState(false); // false on the server and on first client render: no hydration mismatch
  useEffect(() => {
    setBoard(!!document.querySelector(".tpl-board"));
    document.documentElement.dataset.hdr = "ready"; // the shared header has decided whether to step aside (tests wait for this)
  }, [pathname]);
  if (board) return null;
  const on = activeNav(pathname);
  const item = (key: NavKey, href: string, label: string) => (
    <a href={href} {...(on === key ? { "aria-current": "page" as const, className: "on" } : {})}>{label}</a>
  );
  return (
    <header className="site-hdr">
      <div className="b-w b-nv">
        <Link className="sh-brand" href={links.main} aria-label="Growth Atlas, home">
          <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><rect x="1" y="17" width="7" height="12" rx="2" fill="#2FC4B5" /><rect x="11.5" y="9" width="7" height="20" rx="2" fill="#FFC857" /><rect x="22" y="1" width="7" height="28" rx="2" fill="#F0825A" /></svg>
          <span className="b-h">Growth Atlas</span>
        </Link>
        <div className="b-hs"><SearchBox /></div>
        <nav aria-label="Site sections">
          {item("india", links.main, "India")}{item("states", nav.states, "States")}{item("cities", nav.cities, "Cities")}{item("areas", nav.areas, "Areas")}
          <a href={links.area + "#budget"}>Budget Lens</a><a href={links.main + "#read"}>Method</a>
        </nav>
        <ThemeToggle />
        <Link className="sh-acct" href="/account">Account</Link>
        {pill ? <span className="sh-pill" title="Not yet launched: data and pages are still being verified; search engines are asked not to index this site yet.">{pill}</span> : null}
      </div>
    </header>
  );
}
