"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { authCall } from "@/lib/auth-client";
import { ConsoleProvider, useConsole } from "./ConsoleProvider";

type Item = { href: string; label: string; exact?: boolean; plain?: boolean }; // plain: a full page load (a separate service), not a console route
const MEMBER: Item[] = [{ href: "/account", label: "Overview", exact: true }];
const ADVERTISER: Item[] = [{ href: "/account/ads", label: "My ads" }, { href: "/account/ads/creatives", label: "Creatives" }, { href: "/account/ads/analytics", label: "Analytics" }, { href: "/account/ads/leads", label: "Leads" }, { href: "/account/ads/funnel", label: "Funnel" }];
const ADMIN: Item[] = [
  { href: "/account/admin", label: "Dashboard", exact: true },
  { href: "/account/admin/search", label: "Search" },
  { href: "/account/admin/attention", label: "Needs attention" },
  { href: "/account/admin/members", label: "Members" },
  { href: "/account/admin/data", label: "Data and imports" },
  { href: "/account/admin/ads", label: "Advertisers" },
  { href: "/account/admin/pilot", label: "Pilot ads" },
  { href: "/account/admin/pilot/creatives", label: "Creative review" },
  { href: "/account/admin/pilot/manage", label: "Ads: bookings and onboarding" },
  { href: "/account/admin/listings", label: "Listings" },
  { href: "/account/admin/data-ops", label: "Data operations" },
  { href: "/account/admin/audit", label: "Audit log" },
  { href: "/account/admin/ledger", label: "Import ledger" },
  { href: "/account/admin/imports/new", label: "New import" },
  { href: "/account/admin/review", label: "Locality review" },
  { href: "/account/admin/sources", label: "Sources" },
  { href: "/account/admin/coverage", label: "Coverage" },
  { href: "/account/admin/expansion", label: "Expansion" },
  { href: "/account/admin/performance", label: "Performance" },
  { href: "/account/admin/mapping", label: "Source mapping" },
  { href: "/account/admin/activity", label: "Activity" },
];

// The read-only analyst sees only pages whose data routes accept the analyst role (a test pins the matching server list); it never sees a write page.
const ANALYST: Item[] = [
  { href: "/account/admin/search", label: "Search" },
  { href: "/account/admin/attention", label: "Needs attention" },
  { href: "/account/admin/listings", label: "Listings" },
  { href: "/account/admin/data-ops", label: "Data operations" },
  { href: "/account/admin/ledger", label: "Import ledger" },
  { href: "/account/admin/review", label: "Locality review" },
  { href: "/account/admin/sources", label: "Sources" },
  { href: "/account/admin/coverage", label: "Coverage" },
  { href: "/account/admin/expansion", label: "Expansion" },
];

function Nav() {
  const { user } = useConsole();
  const path = usePathname();
  const groups: { title: string; items: Item[] }[] = [{ title: "Account", items: MEMBER }];
  if (user.role === "advertiser" || user.role === "admin") groups.push({ title: "Advertising", items: ADVERTISER });
  if (user.role === "admin") groups.push({ title: "Admin", items: ADMIN });
  if (user.role === "analyst") groups.push({ title: "Analyst (read only)", items: ANALYST });
  const on = (i: Item) => (i.exact ? path === i.href : path === i.href || path.startsWith(`${i.href}/`));
  return (
    <nav className="cs-nav" aria-label="Console">
      {groups.map((g) => (
        <div key={g.title} className="cs-grp">
          <span className="cs-gt">{g.title}</span>
          {g.items.map((i) => i.plain ? /* a separate service behind the proxy, not a Next route: a full page load is right */ /* eslint-disable-next-line @next/next/no-html-link-for-pages */ <a key={i.href} href={i.href} className="cs-it">{i.label}</a> : <Link key={i.href} href={i.href} className="cs-it" aria-current={on(i) ? "page" : undefined}>{i.label}</Link>)}
        </div>
      ))}
    </nav>
  );
}

function Who() {
  const { user } = useConsole();
  async function out() { await authCall("/logout", "POST"); window.location.assign("/login"); }
  return (
    <div className="cs-who">
      <span><b>{user.name || user.email}</b><br /><span className="sub">{user.role === "admin" ? "Admin" : user.role === "analyst" ? "Analyst" : user.role === "advertiser" ? "Advertiser" : "Member"}</span></span>
      <button className="btnlink" onClick={out}>Sign out</button>
    </div>
  );
}

/** The Growth Atlas console frame: one sign-in, a sidebar that changes with the role, the same look as the site. */
export default function Shell({ children }: { children: ReactNode }) {
  return (
    <ConsoleProvider>
      <div className="cs">
        <aside className="cs-side"><Who /><Nav /></aside>
        <div className="cs-main">{children}</div>
      </div>
    </ConsoleProvider>
  );
}
