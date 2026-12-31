import { expect, test } from "@playwright/test";

// Needs a real fixture in the ad_assets volume: AD_FIXTURE=/ad-assets/<sha256>.webp (see deploy/test_ad_assets.sh).
const FIXTURE = process.env.AD_FIXTURE;

test("a same-origin ad image renders under the CSP with no violation", async ({ page }) => {
  test.skip(!FIXTURE, "AD_FIXTURE not set");
  const violations: string[] = [];
  page.on("console", (m) => { if (/content security policy|refused to (load|connect)/i.test(m.text())) violations.push(m.text()); });
  await page.goto("/gujarat/ahmedabad/bopal");
  const loaded = await page.evaluate(async (src) => {
    const img = new Image();
    img.src = src;
    document.body.append(img); // the page CSP governs this load
    await img.decode();
    return { w: img.naturalWidth, h: img.naturalHeight, complete: img.complete };
  }, FIXTURE!);
  expect(loaded.complete).toBe(true);
  expect(loaded.w).toBeGreaterThan(0);
  expect(violations).toEqual([]);
});

test("an image from another origin is blocked by the CSP", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (m) => { if (/content security policy|refused to (load|connect)/i.test(m.text())) violations.push(m.text()); });
  await page.goto("/gujarat/ahmedabad/bopal");
  await page.evaluate(() => { const i = new Image(); i.src = "https://ads.example.invalid/x.webp"; document.body.append(i); });
  await expect.poll(() => violations.length).toBeGreaterThan(0);
});
