import { expect, test } from "@playwright/test";

const WEBP = Buffer.from("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==", "base64");
const SLOTS = ["strip", "feature", "band", "card"] as const; // card1 and card2 share the card box

for (const width of [360, 1440]) {
  test(`every slot renders text-only and image+text at a fixed size, with no layout shift, at ${width}px`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    await page.addInitScript(() => {
      (window as unknown as { __cls: number }).__cls = 0;
      new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!e.hadRecentInput) (window as unknown as { __cls: number }).__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
    });
    await page.route("**/ad-assets/*.webp", (r) => r.fulfill({ status: 200, contentType: "image/webp", body: WEBP }));
    await page.goto("/design/ads", { waitUntil: "load" });
    await page.waitForTimeout(1200);

    for (const slot of SLOTS) {
      const text = page.locator(`section[aria-label="text creatives"] [data-slot="${slot}"]`);
      const image = page.locator(`section[aria-label="image_text creatives"] [data-slot="${slot}"]`);
      const nText = await text.count();
      expect(nText, `${slot} text slots`).toBeGreaterThan(0);
      for (let i = 0; i < nText; i++) {
        const t = text.nth(i), m = image.nth(i);
        await t.scrollIntoViewIfNeeded();
        await expect(t.locator("article")).toHaveAttribute("class", /sp-text/);
        await expect(m.locator("article")).toHaveAttribute("class", /sp-image/);
        // Sponsored label, advertiser, headline and CTA are all visible in both formats
        for (const el of [t, m]) {
          await expect(el.getByText("Sponsored", { exact: true })).toBeVisible();
          await expect(el.getByText("Specimen Homes LLP")).toBeVisible();
          await expect(el.getByRole("heading")).toBeVisible();
          await expect(el.getByRole("link", { name: "Visit site" })).toBeVisible();
          // nothing overflows its fixed box
          const o = await el.locator("article").evaluate((a) => a.scrollHeight - a.clientHeight);
          expect(o, `${slot} content overflows its box by ${o}px`).toBeLessThanOrEqual(1);
        }
        const [bt, bm] = [await t.boundingBox(), await m.boundingBox()];
        expect(Math.round(bt!.height), `${slot} height equal in both formats`).toBe(Math.round(bm!.height));
        expect(Math.round(bt!.width)).toBe(Math.round(bm!.width));
      }
    }
    const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
    expect(cls, "CLS").toBeLessThan(0.05);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
    await page.screenshot({ path: `qa-shots/ad-slots-${width}.png`, fullPage: true });
    await ctx.close();
  });
}
