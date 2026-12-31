import { expect, test } from "@playwright/test";

// Empty house slots shrink on phones ONLY when the page's ads have arrived, the slot has none, and it is entirely below the viewport,
// so no visible content moves. Paid creatives keep their reserved boxes.
const BOPAL = "/gujarat/ahmedabad/bopal";
const empty = { page: "gujarat/ahmedabad/bopal", slots: [] as unknown[] };

test.use({ viewport: { width: 390, height: 844 } });

test("empty house slots below the fold become slim rows without any layout shift", async ({ page }) => {
  await page.addInitScript(() => {
    // CLS counted only from the moment the first slot compacts: page-load shifts (dev server fonts etc.) are not this feature's
    const w = window as unknown as { __cls: number; __t: number | null };
    w.__cls = 0; w.__t = null;
    new MutationObserver(() => { if (w.__t === null && document.querySelector('[data-compact="1"]')) w.__t = performance.now() - 50; }).observe(document, { subtree: true, attributes: true, attributeFilter: ["data-compact"] });
    new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; startTime: number }[]) if (!e.hadRecentInput && w.__t !== null && e.startTime >= w.__t) w.__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
  });
  await page.route("**/api/v1/pages/**/ads*", (rt) => rt.fulfill({ status: 200, contentType: "application/json", headers: { "cache-control": "no-store" }, body: JSON.stringify(empty) }));
  await page.goto(BOPAL);
  const slots = page.locator("[data-slot]");
  const before = await slots.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().height)));
  expect(before.length).toBeGreaterThanOrEqual(5);
  await expect.poll(() => slots.evaluateAll((els) => els.filter((e) => e.getAttribute("data-compact") === "1").length), { timeout: 8000 }).toBeGreaterThan(0);
  const after = await slots.evaluateAll((els) => els.map((e) => ({ h: Math.round(e.getBoundingClientRect().height), compact: e.getAttribute("data-compact") === "1", top: e.getBoundingClientRect().top })));
  for (const a of after) if (a.compact) expect(a.h, "a compact slot is a slim row").toBeLessThanOrEqual(64);
  const total = (xs: number[]) => xs.reduce((s, x) => s + x, 0);
  expect(total(after.map((a) => a.h))).toBeLessThan(total(before) - 300); // real scroll saved
  for (const a of after) if (a.compact) expect(a.top, "only slots that were below the fold shrank").toBeGreaterThan(0);
  await page.waitForTimeout(500);
  const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
  expect(cls, "layout shift caused by compacting").toBeLessThan(0.01);
  // still reachable and operable by keyboard
  const house = page.locator('[data-compact="1"] button.house').first();
  await house.scrollIntoViewIfNeeded();
  await house.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test("a paid creative keeps its reserved box and is never compacted", async ({ page }) => {
  const paid = { slot: "band", kind: "sponsored", ad_kind: "project", ad_id: 1, placement_id: 1, advertiser: "Acme Homes", headline: "Acme homes ready to move in", body: "Near the ring road.", image_url: null, cta_url: "https://example.com/a", rera_project_no: "PR/GJ/1", rera_agent_no: null, rera_qr_asset: null, creative_format: "text", issued_at: 1700000040, hold_id: "a".repeat(32), view_token: "b".repeat(64) };
  await page.route("**/api/v1/pages/**/ads*", (rt) => rt.fulfill({ status: 200, contentType: "application/json", headers: { "cache-control": "no-store" }, body: JSON.stringify({ page: "x", slots: [paid] }) }));
  await page.route("**/api/v1/ads/**", (rt) => rt.fulfill({ status: 200, contentType: "application/json", body: '{"status":"renewed","counted":true}' }));
  await page.goto(BOPAL);
  // wait for the creative itself: the house tile that stands in for it is replaced (a different element) when the ad arrives, and
  // scrolling the stand-in raced that swap ("element is not attached", 3 of 3 runs on the preview behind Caddy)
  await page.locator('[data-ad-slot="band"]').waitFor({ state: "attached" });
  const band = page.locator('[data-slot="band"]').first();
  await band.scrollIntoViewIfNeeded();
  await expect(band.getByText("Sponsored", { exact: true })).toBeVisible();
  expect(await band.getAttribute("data-compact")).toBeNull();
  expect(Math.round((await band.boundingBox())!.height)).toBeGreaterThan(150); // the full reserved geometry
});

test("a client-side navigation from an empty page to one with a paid creative starts at the full reserved size and never jumps", async ({ page }) => {
  const paid = { slot: "band", kind: "sponsored", ad_kind: "project", ad_id: 1, placement_id: 1, advertiser: "Acme Homes", headline: "Acme homes ready to move in", body: "Near the ring road.", image_url: null, cta_url: "https://example.com/a", rera_project_no: "PR/GJ/1", rera_agent_no: null, rera_qr_asset: null, creative_format: "text", issued_at: 1700000040, hold_id: "a".repeat(32), view_token: "b".repeat(64) };
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number; __from: number };
    w.__cls = 0; w.__from = 0;
    new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; startTime: number }[]) if (!e.hadRecentInput && e.startTime >= w.__from) w.__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
  });
  await page.route("**/api/v1/pages/**/ads*", async (rt) => {
    const isBopal = new URL(rt.request().url()).pathname.includes("/bopal/");
    if (!isBopal) await new Promise((ok) => setTimeout(ok, 600)); // the next page's ads arrive late: the box must hold meanwhile
    await rt.fulfill({ status: 200, contentType: "application/json", headers: { "cache-control": "no-store" }, body: JSON.stringify(isBopal ? empty : { page: "x", slots: [paid] }) });
  });
  await page.route("**/api/v1/ads/**", (rt) => rt.fulfill({ status: 200, contentType: "application/json", body: '{"status":"renewed","counted":true}' }));
  await page.goto(BOPAL);
  await expect.poll(() => page.locator('[data-compact="1"]').count(), { timeout: 8000 }).toBeGreaterThan(0); // the empty page compacted
  const link = page.locator('a[href^="/gujarat/ahmedabad/"]:not([href$="/bopal"])').filter({ hasText: /\w/ }).last();
  const target = await link.getAttribute("href");
  await link.scrollIntoViewIfNeeded();
  await page.evaluate(() => { const w = window as unknown as { __from: number; __cls: number }; w.__from = performance.now(); w.__cls = 0; });
  await link.click();
  await expect(page).toHaveURL(new RegExp(`${target}$`));
  await expect.poll(() => page.evaluate(() => document.querySelectorAll("[data-slot]").length)).toBeGreaterThan(0);
  const first = await page.locator('[data-slot="band"]').first().evaluate((e) => ({ h: Math.round(e.getBoundingClientRect().height), c: e.getAttribute("data-compact") }));
  expect(first.c, "the new page's slot starts un-compacted").toBeNull();
  expect(first.h, "...at the full reserved size").toBeGreaterThan(150);
  await expect(page.locator('[data-slot="band"]').first().getByText("Sponsored", { exact: true })).toBeVisible({ timeout: 8000 });
  await page.waitForTimeout(500);
  expect(await page.evaluate(() => (window as unknown as { __cls: number }).__cls), "no shift when the paid creative arrives").toBeLessThan(0.02);
});
