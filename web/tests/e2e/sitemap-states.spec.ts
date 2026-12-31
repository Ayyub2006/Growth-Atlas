import { expect, test } from "@playwright/test";

// A state page and the state sitemap must agree: every indexable state page is listed, and no noindex page is.
test("the state sitemap lists exactly the indexable state pages", async ({ page, request }) => {
  const xml = await (await request.get("/sitemaps/state.xml")).text();
  const listed = Array.from(xml.matchAll(/<loc>[^<]*?(\/[a-z-]+)<\/loc>/g)).map((m) => m[1]);
  expect(listed).toContain("/gujarat");
  for (const s of ["/maharashtra", "/delhi", "/karnataka", "/gujarat"]) {
    await page.goto(s);
    const robots = (await page.locator('meta[name="robots"]').getAttribute("content")) ?? "";
    const indexable = /\bindex\b/.test(robots) && !/noindex/.test(robots);
    expect(listed.includes(s), `${s} (robots: ${robots})`).toBe(indexable);
  }
});
