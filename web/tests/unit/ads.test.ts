import { describe, expect, it } from "vitest";
import { adFeedUrl, applyRenewal, isSafeUrl, renewBody, toCreative, viewBody, type ServerSlot } from "@/lib/ads";

const SHA = "b".repeat(64);
const slot = (over: Partial<ServerSlot> = {}): ServerSlot => ({
  slot: "feature", kind: "sponsored", ad_kind: "project", ad_id: 1, placement_id: 7, advertiser: "Acme Homes", headline: "Ready flats", body: "Near the ring road",
  image_url: `/ad-assets/${SHA}.webp`, cta_url: "https://acme.example/p", rera_project_no: "PR/GJ/AHMEDABAD/1", rera_agent_no: null, rera_qr_asset: `/ad-assets/${SHA}.png`,
  creative_format: "image_text", issued_at: 1700000040, hold_id: "a".repeat(32), view_token: "c".repeat(64), ...over,
});

describe("sponsored creative mapping", () => {
  it("maps a project ad with its RERA number and QR", () => {
    const c = toCreative(slot(), false)!;
    expect(c).toMatchObject({ slot: "feature", creative_format: "image_text", advertiser: "Acme Homes", rera_no: "PR/GJ/AHMEDABAD/1", qr_url: `/ad-assets/${SHA}.png`, image_url: `/ad-assets/${SHA}.webp` });
  });
  it("prefers text when the visitor asked to save data", () => {
    const c = toCreative(slot(), true)!;
    expect(c.creative_format).toBe("text");
    expect(c.image_url).toBeNull();
  });
  it("falls back to text when the image is not a same-origin ad asset", () => {
    expect(toCreative(slot({ image_url: "https://evil.example/x.webp" }), false)!.creative_format).toBe("text");
  });
  it("uses the agent number when there is no project number", () => {
    expect(toCreative(slot({ rera_project_no: null, rera_agent_no: "A/GJ/1" }), false)!.rera_no).toBe("A/GJ/1");
  });
  it("never renders a house slot, a missing field or an unsafe link as an ad", () => {
    expect(toCreative({ slot: "strip", kind: "house" }, false)).toBeNull();
    expect(toCreative(slot({ cta_url: "javascript:alert(1)" }), false)).toBeNull();
    expect(toCreative(slot({ headline: "" }), false)).toBeNull();
  });
  it("accepts only http(s) links", () => {
    expect(isSafeUrl("https://a.example/x")).toBe(true);
    expect(isSafeUrl("http://a.example")).toBe(true);
    for (const u of ["javascript:1", "data:text/html,x", "//a.example", "/relative", ""]) expect(isSafeUrl(u), u).toBe(false);
  });
});

describe("ad requests", () => {
  it("builds the feed URL from the page path, lowercased, with the tab id", () => {
    expect(adFeedUrl("/Gujarat/Ahmedabad/Bopal/", "tab-12345678")).toBe("/api/v1/pages/gujarat/ahmedabad/bopal/ads?sid=tab-12345678");
  });
  it("renews with the slot's current credentials and takes the new ones from the answer", () => {
    const s = slot();
    expect(renewBody("gujarat/ahmedabad/bopal", s)).toEqual({ page: "gujarat/ahmedabad/bopal", slot: "feature", placement_id: 7, issued_at: 1700000040, hold_id: s.hold_id, view_token: s.view_token });
    const next = applyRenewal(s, { status: "renewed", hold_id: "d".repeat(32), issued_at: 1700000200, view_token: "e".repeat(64) });
    expect(next).toMatchObject({ hold_id: "d".repeat(32), issued_at: 1700000200, view_token: "e".repeat(64) });
    expect(applyRenewal(s, { status: "unavailable" })).toBeNull();
    expect(applyRenewal(s, { status: "killed" })).toBeNull();
  });
  it("sends a view beacon with the hold, the token and the measured visibility", () => {
    const b = viewBody("sess-12345678", "gujarat/ahmedabad/bopal", slot(), 1000, 0.62);
    expect(b).toMatchObject({ session_id: "sess-12345678", event: "impression", visible_ms: 1000, visible_ratio: 0.62, placement_id: 7, hold_id: "a".repeat(32), view_token: "c".repeat(64) });
  });
});
