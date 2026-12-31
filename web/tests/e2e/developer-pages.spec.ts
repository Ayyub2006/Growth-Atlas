import { expect, test } from "@playwright/test";

// Developer profile pages (Nash 2026-12-12): a builder with many projects, a mid one and a one-project one.
const BUILDERS: [string, boolean][] = [["vadodara-urban-development-authority", true], ["mahadev-developers-ahmedabad", true], ["24-carat-projects-llp", false]];

for (const [slug, indexable] of BUILDERS) test(`developer profile /gujarat/developers/${slug}: renders, sourced panels, robots ${indexable ? "index" : "noindex"}, no overflow at 375`, async ({ page }) => {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  await page.setViewportSize({ width: 375, height: 800 });
  const res = await page.goto(`/gujarat/developers/${slug}`, { waitUntil: "load" });
  expect(res?.status()).toBe(200);
  await expect(page.locator("h1")).toHaveCount(1);
  await page.waitForSelector("html[data-hdr=ready]"); // the shared header has stepped aside (it removes itself after hydration)
  const r = await page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    const panels = [...document.querySelectorAll(".dp")];
    return {
      dup: [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))],
      noSource: panels.filter((p) => !(p.querySelector(".dp-s")?.textContent ?? "").trim()).length,
      panels: panels.length,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      robots: document.querySelector('meta[name="robots"]')?.getAttribute("content") ?? "",
      coverage: !!document.querySelector("[data-dev-coverage]"),
      contact: /mailto:|tel:/.test(document.body.innerHTML),
    };
  });
  expect(r.dup, "duplicate element ids").toEqual([]);
  expect(r.panels).toBeGreaterThan(3);
  expect(r.noSource, "panels without a source line").toBe(0);
  expect(r.overflow, "horizontal overflow at 375").toBeLessThanOrEqual(1);
  expect(r.coverage).toBe(true);
  expect(r.contact, "no contact links on a visitor page").toBe(false);
  expect(r.robots.includes("noindex")).toBe(!indexable);
  expect(errs, "page errors").toEqual([]);
});

test("developer sitemap lists indexable builders only; the index and an unknown slug behave", async ({ request }) => {
  const sm = await (await request.get("/sitemaps/developer")).text();
  expect(sm).toContain("/gujarat/developers/mahadev-developers-ahmedabad");
  expect(sm).not.toContain("/gujarat/developers/24-carat-projects-llp");
  expect((await request.get("/gujarat/developers")).status()).toBe(200);
  expect((await request.get("/gujarat/developers/no-such-builder-xyz")).status()).toBe(404);
  expect((await request.get("/rajasthan/developers/mahadev-developers-ahmedabad")).status()).toBe(404);
});
