import { expect, test } from "@playwright/test";

// Caddy must never add or override cache headers on /api/*; the API decides per endpoint.
test("Caddy adds no cache header of its own on /api", async ({ request }) => {
  const get = await request.get("/api/v1/localities/bopal?city=ahmedabad");
  expect(get.headers()["cache-control"] ?? "").not.toContain("stale-while-revalidate=300"); // the retired blanket header
  const post = await request.post("/api/v1/ads/events", { data: {}, failOnStatusCode: false });
  expect(post.headers()["cache-control"] ?? "").not.toMatch(/public|max-age=[1-9]/);
});

// Strict per-endpoint policy, enforced once the API sets it (STRICT_API_CACHE=1): public for non-PII GETs, no-store for the rest.
test("API cache policy through Caddy", async ({ request }) => {
  test.skip(process.env.STRICT_API_CACHE !== "1", "set STRICT_API_CACHE=1 once the API sets per-endpoint Cache-Control");
  expect((await request.get("/api/v1/localities/bopal?city=ahmedabad")).headers()["cache-control"]).toMatch(/public/);
  expect((await request.post("/api/v1/ads/events", { data: {}, failOnStatusCode: false })).headers()["cache-control"]).toContain("no-store");
  expect((await request.post("/api/v1/leads/otp", { data: {}, failOnStatusCode: false })).headers()["cache-control"]).toContain("no-store");
});
