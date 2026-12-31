import { describe, expect, it } from "vitest";
import robots from "@/app/robots";

type Rule = { allow?: string | string[]; disallow?: string | string[] };
const list = (v?: string | string[]) => (v === undefined ? [] : Array.isArray(v) ? v : [v]);

/** RFC 9309 matching: the rule with the longest matching path wins; Allow wins a tie. */
function allowed(rule: Rule, path: string): boolean {
  const hits = [...list(rule.allow).map((p) => ({ p, ok: true })), ...list(rule.disallow).map((p) => ({ p, ok: false }))].filter((r) => path.startsWith(r.p));
  if (hits.length === 0) return true;
  hits.sort((a, b) => b.p.length - a.p.length || Number(b.ok) - Number(a.ok));
  return hits[0].ok;
}

describe("robots.txt", () => {
  const r = robots().rules;
  const rule = (Array.isArray(r) ? (r as Rule[])[0] : r) as Rule;
  it("lets crawlers fetch the dataset downloads named in the Dataset JSON-LD", () => {
    for (const path of ["/api/v1/datasets", "/api/v1/datasets/city_listing_summary", "/api/v1/datasets/gujarat_listing_summary?state=Gujarat&city=Ahmedabad&limit=1000"]) expect(allowed(rule, path), path).toBe(true);
  });
  it("keeps admin and every other API path blocked", () => {
    for (const path of ["/admin", "/admin/x", "/api/", "/api/v1/localities/bopal", "/api/v1/states/gujarat/stats", "/api/v1/ads/serve", "/api/v2/datasets"]) expect(allowed(rule, path), path).toBe(false);
  });
  it("leaves the public pages crawlable", () => {
    for (const path of ["/", "/gujarat", "/datasets/city-listings", "/datasets/gujarat-listings"]) expect(allowed(rule, path), path).toBe(true);
  });
});
