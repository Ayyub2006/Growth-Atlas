// Pure helpers for sponsored placements (Plan 3 A7). The wire shapes mirror platform/src/atlas_platform/ads/api.py:
//   GET  /api/v1/pages/{path}/ads        -> {page, slots: ServerSlot[5]}   (no-store: one hold per sponsored slot)
//   POST /api/v1/ads/hold/renew          -> {status: renewed|reacquired|unavailable|killed, hold_id, issued_at, view_token}
//   POST /api/v1/ads/events              -> {counted}
import type { AdCreative } from "@/components/SponsoredAd";
import { isAdAsset, isQrAsset } from "./adimage";

export type SlotName = AdCreative["slot"];
export type ServerSlot = {
  slot: SlotName;
  kind: "house" | "sponsored";
  ad_kind?: "project" | "agent" | "broker" | string;
  ad_id?: number;
  placement_id?: number;
  advertiser?: string;
  headline?: string;
  body?: string | null;
  image_url?: string | null;
  cta_url?: string;
  rera_project_no?: string | null;
  rera_agent_no?: string | null;
  rera_qr_asset?: string | null;
  creative_format?: "text" | "image_text";
  issued_at?: number;
  hold_id?: string;
  view_token?: string;
};
export type Renewal = { status: "renewed" | "reacquired" | "unavailable" | "killed"; hold_id?: string; issued_at?: number; view_token?: string };

export const isSafeUrl = (u: string): boolean => /^https?:\/\/[^\s]+$/i.test(u);

/** The creative to draw, or null when the slot must stay a house tile. Save-Data and a bad image both select the text layout. */
export function toCreative(s: ServerSlot, saveData: boolean): AdCreative | null {
  if (s.kind !== "sponsored" || !s.headline || !s.advertiser || !s.cta_url || !isSafeUrl(s.cta_url)) return null;
  const image = !saveData && s.creative_format === "image_text" && s.image_url && isAdAsset(s.image_url) ? s.image_url : null;
  return {
    slot: s.slot, creative_format: image ? "image_text" : "text", advertiser: s.advertiser, headline: s.headline, body: s.body ?? null,
    cta_url: s.cta_url, image_url: image, image_alt: "", rera_no: s.rera_project_no ?? s.rera_agent_no ?? null,
    qr_url: s.rera_qr_asset && isQrAsset(s.rera_qr_asset) ? s.rera_qr_asset : null,
  };
}

export const adFeedUrl = (pathname: string, sid: string): string => `/api/v1/pages/${pathname.replace(/^\/+|\/+$/g, "").toLowerCase()}/ads?sid=${encodeURIComponent(sid)}`;

export const renewBody = (page: string, s: ServerSlot) => ({ page, slot: s.slot, placement_id: s.placement_id, issued_at: s.issued_at, hold_id: s.hold_id, view_token: s.view_token });

/** The slot with the credentials from a successful renewal, or null (unavailable, killed, malformed): the caller never beacons then. */
export function applyRenewal(s: ServerSlot, r: Renewal): ServerSlot | null {
  if ((r.status !== "renewed" && r.status !== "reacquired") || !r.hold_id || !r.issued_at || !r.view_token) return null;
  return { ...s, hold_id: r.hold_id, issued_at: r.issued_at, view_token: r.view_token };
}

export const viewBody = (sessionId: string, page: string, s: ServerSlot, visibleMs: number, ratio: number, event: "impression" | "open" = "impression") => ({
  session_id: sessionId, page, slot: s.slot, placement_id: s.placement_id, issued_at: s.issued_at, hold_id: s.hold_id, view_token: s.view_token,
  event, visible_ms: visibleMs, visible_ratio: Math.round(ratio * 100) / 100,
});
