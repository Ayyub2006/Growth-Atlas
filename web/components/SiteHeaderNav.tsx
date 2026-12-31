"use client";
import { ChevronDown, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { LogoMark } from "./Logo";
import SearchBox from "./SearchBox";
import ThemeToggle from "./ThemeToggle";
import { activeNav, type NavKey } from "./site-nav";

export type HeaderProps = {
  links: { main: string; area: string };
  nav: { states: string; cities: string; areas: string };
  pill: string;
  variant?: "site" | "board";
};

const MARKET_HUBS = [
  { href: "/gujarat", label: "Gujarat", meta: "State · deep data" },
  { href: "/gujarat/ahmedabad", label: "Ahmedabad", meta: "City · area ranges" },
  { href: "/gujarat/surat", label: "Surat", meta: "City · market report" },
  { href: "/gujarat/vadodara", label: "Vadodara", meta: "City · market report" },
  { href: "/gujarat/gandhinagar", label: "Gandhinagar", meta: "City · market report" },
  { href: "/gujarat/gift-city", label: "GIFT City", meta: "Zone · GujRERA" },
];

export default function SiteHeaderNav({ links, nav, pill, variant = "site" }: HeaderProps) {
  const pathname = usePathname() || "/";
  const on = activeNav(pathname);
  const pathOnly = pathname.split(/[?#]/)[0];
  const isFinance = pathOnly === "/housing-finance";
  const isMethod = pathOnly === "/how-we-calculate";
  const isAccount = pathOnly === "/account" || pathOnly.startsWith("/account/");

  const [exploreOpen, setExploreOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const menuId = useId();
  const drawerId = useId();
  const dropRef = useRef<HTMLDivElement | null>(null);
  const prevPath = useRef(pathname);

  // Close menus on route change
  useEffect(() => {
    if (prevPath.current !== pathname) {
      prevPath.current = pathname;
      setExploreOpen(false);
      setDrawerOpen(false);
    }
  }, [pathname]);

  // Outside click and Escape handling for dropdown
  useEffect(() => {
    if (!exploreOpen) return;
    const onDown = (e: MouseEvent) => {
      if (dropRef.current && !dropRef.current.contains(e.target as Node)) setExploreOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExploreOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [exploreOpen]);

  // Escape & body scroll lock for mobile drawer
  useEffect(() => {
    if (!drawerOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      document.removeEventListener("keydown", onKey);
    };
  }, [drawerOpen]);

  const placeLink = (key: NavKey, href: string, label: string) => (
    <a href={href} {...(on === key ? { "aria-current": "page" as const, className: "on" } : {})}>
      {label}
    </a>
  );

  const cls = variant === "board" ? "ga-hdr ga-hdr-board" : "site-hdr ga-hdr";

  return (
    <header className={cls} role={variant === "board" ? "banner" : undefined}>
      <div className="b-w b-nv ga-hdr-inner">
        <Link className="sh-brand ga-brand" href={links.main} aria-label="Growth Atlas, home">
          <LogoMark size={28} />
          <span className="b-h ga-wordmark">
            Growth <span className="brand-a">Atlas</span>
          </span>
        </Link>

        <div className="b-hs ga-hdr-search">
          <SearchBox inputId={variant === "board" ? "board-search" : "areasearch"} />
        </div>

        <nav aria-label="Site sections" className="ga-nav">
          <div className="ga-drop" ref={dropRef}>
            <button
              type="button"
              className="ga-drop-btn"
              aria-expanded={exploreOpen}
              aria-controls={menuId}
              onClick={() => setExploreOpen((v) => !v)}
            >
              <span>Explore Markets</span>
              <ChevronDown size={14} strokeWidth={2} className={exploreOpen ? "ga-chev open" : "ga-chev"} aria-hidden="true" />
            </button>
            {exploreOpen ? (
              <div id={menuId} className="ga-drop-panel" role="region" aria-label="Explore housing markets">
                <div className="ga-drop-col">
                  <p className="ga-drop-head">Hierarchy</p>
                  <Link href="/india" onClick={() => setExploreOpen(false)}>India Overview</Link>
                  <a href={nav.states} onClick={() => setExploreOpen(false)}>All States &amp; UTs</a>
                  <a href={nav.cities} onClick={() => setExploreOpen(false)}>Cities with Data</a>
                  <a href={nav.areas} onClick={() => setExploreOpen(false)}>Locality Directory</a>
                </div>
                <div className="ga-drop-col">
                  <p className="ga-drop-head">Active Coverage</p>
                  {MARKET_HUBS.map((h) => (
                    <Link key={h.href} href={h.href} className="ga-hub-link" onClick={() => setExploreOpen(false)}>
                      <span className="ga-hub-name">{h.label}</span>
                      <span className="ga-hub-meta">{h.meta}</span>
                    </Link>
                  ))}
                </div>
              </div>
            ) : null}
          </div>

          {placeLink("india", links.main, "India")}
          {placeLink("states", nav.states, "States")}
          {placeLink("cities", nav.cities, "Cities")}
          {placeLink("areas", nav.areas, "Areas")}
          <a href={links.area + "#budget"}>Budget Lens</a>
          <Link href="/housing-finance" {...(isFinance ? { "aria-current": "page" as const, className: "on" } : {})}>
            Housing Finance
          </Link>
          <Link href="/how-we-calculate" {...(isMethod ? { "aria-current": "page" as const, className: "on" } : {})}>
            Method
          </Link>
        </nav>

        <div className="ga-hdr-actions">
          <ThemeToggle />
          <Link
            className={isAccount ? "sh-acct ga-acct on" : "sh-acct ga-acct"}
            href="/account"
            {...(isAccount ? { "aria-current": "page" as const } : {})}
          >
            Account
          </Link>
          {pill ? (
            <span
              className="sh-pill ga-pill"
              title="Not yet launched: data and pages are still being verified; search engines are asked not to index this site yet."
            >
              {pill}
            </span>
          ) : null}
          <button
            type="button"
            className="ga-menu-btn"
            aria-label={drawerOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={drawerOpen}
            aria-controls={drawerId}
            onClick={() => setDrawerOpen((v) => !v)}
          >
            {drawerOpen ? <X size={20} strokeWidth={1.85} aria-hidden="true" /> : <Menu size={20} strokeWidth={1.85} aria-hidden="true" />}
          </button>
        </div>
      </div>

      {drawerOpen ? (
        <div className="ga-drawer-backdrop" onClick={() => setDrawerOpen(false)}>
          <div
            id={drawerId}
            className="ga-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Site navigation"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="ga-drawer-head">
              <Link className="ga-brand" href={links.main} onClick={() => setDrawerOpen(false)}>
                <LogoMark size={26} />
                <span className="ga-wordmark">
                  Growth <span className="brand-a">Atlas</span>
                </span>
              </Link>
              <button type="button" className="ga-menu-btn" aria-label="Close navigation menu" onClick={() => setDrawerOpen(false)}>
                <X size={20} strokeWidth={1.85} aria-hidden="true" />
              </button>
            </div>

            <div className="ga-drawer-search">
              <SearchBox inputId="drawer-search" />
            </div>

            <div className="ga-drawer-group">
              <p className="ga-drop-head">Explore Markets</p>
              <a href={links.main} onClick={() => setDrawerOpen(false)} aria-current={on === "india" ? "page" : undefined}>India Overview</a>
              <a href={nav.states} onClick={() => setDrawerOpen(false)} aria-current={on === "states" ? "page" : undefined}>States &amp; UTs</a>
              <a href={nav.cities} onClick={() => setDrawerOpen(false)} aria-current={on === "cities" ? "page" : undefined}>Cities</a>
              <a href={nav.areas} onClick={() => setDrawerOpen(false)} aria-current={on === "areas" ? "page" : undefined}>Areas</a>
            </div>

            <div className="ga-drawer-group">
              <p className="ga-drop-head">Active Hubs</p>
              <div className="ga-drawer-chips">
                {MARKET_HUBS.map((h) => (
                  <Link key={h.href} href={h.href} onClick={() => setDrawerOpen(false)}>
                    {h.label}
                  </Link>
                ))}
              </div>
            </div>

            <div className="ga-drawer-group">
              <p className="ga-drop-head">Research &amp; Tools</p>
              <a href={links.area + "#budget"} onClick={() => setDrawerOpen(false)}>Budget Lens</a>
              <Link href="/housing-finance" onClick={() => setDrawerOpen(false)} aria-current={isFinance ? "page" : undefined}>Housing Finance</Link>
              <Link href="/how-we-calculate" onClick={() => setDrawerOpen(false)} aria-current={isMethod ? "page" : undefined}>Methodology</Link>
              <Link href="/data-credits" onClick={() => setDrawerOpen(false)}>Data Credits</Link>
            </div>

            <div className="ga-drawer-foot">
              <Link className="btn ga-drawer-acct" href="/account" onClick={() => setDrawerOpen(false)}>
                Account
              </Link>
              {pill ? <span className="ga-pill">{pill}</span> : null}
            </div>
          </div>
        </div>
      ) : null}
    </header>
  );
}
