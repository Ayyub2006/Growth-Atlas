/* Shapes returned by /api/v1/auth/admin/* (the console dashboard, member list and activity). */
export type Overview = {
  generated_at: string;
  members: { total: number; admins: number; advertisers: number; disabled: number; new_7d: number; new_30d: number; active_7d: number };
  traffic: { views_7d: number; visitors_7d: number; js_errors_7d: number; by_day: { day: string; views: number }[]; top_pages: { path: string; views: number }[] };
  data: {
    datasets: { id: string; title: string; as_of: string | null }[];
    drops: { id: string; status: string; received_at: string; tables: number; rows: number }[];
    city_listings: { cities: number; listings_used: number };
    imports_30d: Record<string, number>;
  };
  ads: { advertisers: number; ads_by_status: Record<string, number>; live_placements: number; leads: number };
};
export type MemberRow = { id: number; email: string; name: string | null; role: "member" | "advertiser" | "analyst" | "admin"; status: "active" | "disabled"; created_at: string; last_login_at: string | null; totp_confirmed: boolean };
export type AuditEvent = { at: string; actor: number | null; action: string; target: number | null; detail: Record<string, string> | null };

export const ist = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }) : "never");
export const ageDays = (iso: string | null, now = Date.now()) => (iso ? Math.max(0, Math.floor((now - new Date(iso).getTime()) / 86_400_000)) : null);
export const STALE_DAYS = 14; // the dataset page's own rule: older than two weeks is labelled stale
export const roleLabel = (r: string) => (r === "admin" ? "Admin" : r === "analyst" ? "Analyst" : r === "advertiser" ? "Advertiser" : "Member");
/** "1 member", "2 members": a count with its noun in the right number. */
export const pl = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

/** Pilot-ads views (admin, read-only): the shapes /admin/pilot/* return. Counts and advertiser names only. */
export type PilotCheck = { id: string; label: string; value: number; need: number; ok: boolean };
export type PilotGate = { checks: PilotCheck[]; ready: boolean };
export type PilotPlacement = { id: number; page_path: string; slot: string; lane: number; from: string; to_exclusive: string; advertiser: string; priority: string | null };
export type PilotBookings = { placements: PilotPlacement[]; holds: { page_path: string; slot: string; lane: number; week_start: string; expires_at: string }[]; approved_ads: number };
export type PilotFunnelCounts = { eligible: number; served: number; viewable: number; opens: number; form_starts: number; verified_leads: number };
export type PilotFunnel = { from: string; to: string; rows: (PilotFunnelCounts & { placement_id: number; page_path: string; slot: string; advertiser: string })[]; totals: (PilotFunnelCounts & { advertiser: string })[] };
/** "12.5%": a share of a whole, or "n/a" when there is nothing to divide by (never a made-up zero). */
export const pct = (part: number, whole: number) => (whole > 0 ? `${((part / whole) * 100).toFixed(1)}%` : "n/a");

/** Advertiser console (own rows only; the API reads the advertiser from the session). */
export const LEAD_STATUSES = ["new", "contacted", "site_visit", "won", "lost"] as const;
export type LeadStatus = (typeof LEAD_STATUSES)[number];
export type AdvLead = { lead_id: number; received_at: string; ad_id: number | null; headline: string | null; page_path: string | null; status: LeadStatus; notes: string; follow_up: string | null };
export type AdvCreative = { ad_id: number; slot: string; kind: string; headline: string | null; status: string; reject_reason: string | null; updated_at: string };

/** Admin writes: the audited log, and the source mapping editor ("our_field=file column" lines, as the old admin showed them). */
export type AdminWrite = { at: string; actor: number; route: string; target: string | null; detail: Record<string, string | number | boolean> | null };
export const mappingToText = (m: Record<string, string>): string => Object.entries(m).map(([k, v]) => `${k}=${v}`).join("\n");
/** Lines to an object; a line without "=" or with an empty side is an error the caller shows. */
export function textToMapping(text: string): { mapping: Record<string, string> } | { error: string } {
  const mapping: Record<string, string> = {};
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const i = line.indexOf("=");
    const k = i < 0 ? "" : line.slice(0, i).trim();
    const v = i < 0 ? "" : line.slice(i + 1).trim();
    if (!k || !v) return { error: "Every line must look like our_field=file column." };
    mapping[k] = v;
  }
  return "source_key" in mapping ? { mapping } : { error: "A mapping needs a source_key line." };
}

/** Creative review queue (admin): one creative with everything needed to judge it, and its status history (newest first). */
export type QueueHistory = { at: string; from: string | null; to: string; actor: string | null };
export type QueueCreative = {
  ad_id: number; advertiser: string; kind: "project" | "broker"; slot: string; headline: string; body: string | null; image_url: string | null; cta_url: string;
  rera_project_no: string | null; rera_agent_no: string | null; rera_qr_asset: string | null; creative_format: string; status: string; reject_reason: string | null;
  created_at: string; updated_at: string; verified: boolean; agent_verified: boolean; qr_verified: boolean; violations: string[]; history: QueueHistory[];
};
/** A creative's landing link is shown as a link only when it is https; anything else is plain text. */
export const httpsHref = (u: string | null): string | null => (u && /^https:\/\/[^\s]+$/.test(u) ? u : null);
