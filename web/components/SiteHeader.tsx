"use client";
/* The ONE site header. Board pages (.tpl-board) render SiteHeaderNav via BoardHeader (same markup, same classes); every other page gets
   this one from the root layout. It steps aside (CSS first, then removed from the DOM after hydration) whenever a board is on the page,
   so a page never carries two headers or two #themebtn buttons. */
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import SiteHeaderNav from "./SiteHeaderNav";

type Props = { links: { main: string; area: string }; nav: { states: string; cities: string; areas: string }; pill: string };

export default function SiteHeader({ links, nav, pill }: Props) {
  const pathname = usePathname();
  const [board, setBoard] = useState(false); // false on the server and on first client render: no hydration mismatch
  useEffect(() => {
    setBoard(!!document.querySelector(".tpl-board"));
    document.documentElement.dataset.hdr = "ready"; // the shared header has decided whether to step aside (tests wait for this)
  }, [pathname]);
  if (board) return null;
  return <SiteHeaderNav variant="site" links={links} nav={nav} pill={pill} />;
}
