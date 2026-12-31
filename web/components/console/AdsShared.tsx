"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { useConsole } from "./ConsoleProvider";

/* Shared by the advertiser pages (funnel, creatives, builder). Everything comes from /api/v1/auth/advertiser/*; the advertiser is never named in a request. */
export type AdsProfile = { advertiser: string; kind: "broker" | "project"; slots: string[]; slot_labels: Record<string, string> };
export type AdsPlacement = { placement_id: number; page_path: string; slot: string; lane: number; from: string; last_day: string; state: string; ad_id: number; headline: string | null; ad_status: string; creative_format: string };
export type AdsFunnelRow = { placement_id: number; page_path: string; slot: string; ad_id: number; headline: string | null; eligible: number; served: number; measurable: number; viewable: number; opens: number; form_starts: number; verified_leads: number; page_first_day: string | null; forecast_per_day: number | null; ctr: string | null };
export type AdsCreativeRow = { ad_id: number; slot: string; kind: string; headline: string | null; status: string; reject_reason: string | null; updated_at: string; creative_format: string };
export type AdsCreative = { ad_id: number; slot: string; ad_kind: string; advertiser: string; headline: string | null; body: string | null; image_url: string | null; cta_url: string | null; rera_project_no: string | null; rera_agent_no: string | null; rera_qr_asset: string | null; creative_format: string; status: string; reject_reason: string | null; agent_verified: boolean; qr_verified: boolean };
export type AdsCheck = { id: string; label: string; ok: boolean | null; detail: string; required: boolean };
export type AdsPreview = { slot: string; format: string; label: string; html: string };
export type AdsBuild = { checklist: AdsCheck[]; previews: AdsPreview[]; ready: boolean };

export const words = (s: string) => s.replace(/_/g, " ");

const LINKS = [
  { href: "/account/ads", label: "Overview" },
  { href: "/account/ads/funnel", label: "Placements and funnel" },
  { href: "/account/ads/analytics", label: "Analytics" },
  { href: "/account/ads/leads", label: "Leads" },
  { href: "/account/ads/creatives", label: "Creatives" },
] as const;

/** The advertiser pages' own tab row, plus the leads download. A non-advertiser gets the explanation instead of the page. */
export function AdsFrame({ title, current, children }: { title: string; current: string; children: ReactNode }) {
  const { user } = useConsole();
  if (user.role !== "advertiser") return <div className="card auth-card"><p>The advertiser area is for advertiser accounts. <Link href="/account">Back to your overview</Link>.</p></div>;
  return (
    <>
      <h1>{title}</h1>
      <nav aria-label="Advertiser pages" style={{ display: "flex", flexWrap: "wrap", gap: 8, margin: "8px 0 16px" }}>
        {LINKS.map((l) => <Link key={l.href} href={l.href} className={l.href === current ? "btn" : "btn ghost"} aria-current={l.href === current ? "page" : undefined}>{l.label}</Link>)}
        {/* a download, not a page: a plain link to the route handler (an attachment), never client-routed */}
        <a className="btn ghost" href="/account/ads/leads.csv" download>Download leads (CSV)</a>
      </nav>
      {children}
    </>
  );
}

type Reply<T> = { ok: boolean; status: number; data: T & { error?: string; message?: string } };

/** A multipart POST (the builder: text fields plus up to two images). Same origin; the browser sets the boundary. */
export async function postForm<T = Record<string, unknown>>(path: string, body: FormData | null): Promise<Reply<T>> {
  try {
    const res = await fetch(`/api/v1/auth${path}`, { method: "POST", credentials: "same-origin", cache: "no-store", body: body ?? undefined });
    const data = (await res.json().catch(() => ({}))) as Reply<T>["data"];
    return { ok: res.ok, status: res.status, data };
  } catch {
    return { ok: false, status: 0, data: { error: "network", message: "Could not reach the server. Check your connection and try again." } as Reply<T>["data"] };
  }
}
