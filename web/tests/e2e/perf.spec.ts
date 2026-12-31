import { expect, test } from "@playwright/test";

import { BUDGET, kb, metrics, mobilePage, total, type M, type Net } from "./helpers/vitals";

test("locality page meets the mobile budgets before any map interaction", async ({ browser }) => {
  const { ctx, page, net } = await mobilePage(browser);
  await page.goto("/gujarat/ahmedabad/bopal", { waitUntil: "load" });
  await page.waitForTimeout(1500);
  await page.locator("#why-price > summary").tap(); // an interaction for INP
  await page.getByRole("button", { name: "Switch colour theme" }).tap();
  await page.waitForTimeout(500);
  const m = await metrics(page);
  const out = { LCP_ms: Math.round(m.lcp), CLS: +m.cls.toFixed(4), INP_ms: Math.round(m.inp), JS_KB: kb(net.bytes.Script), total_KB: kb(total(net)), fonts_KB: kb(net.bytes.Font), by_type_KB: Object.fromEntries(Object.entries(net.bytes).map(([k, v]) => [k, kb(v)])) };
  console.log("PERF bopal@360 slow4g", JSON.stringify(out));
  console.log("PERF bopal@360 events", JSON.stringify((await page.evaluate(() => (window as unknown as { __m: M }).__m.events ?? [])).slice(0, 40)));
  expect(net.urls.filter((u) => /\/tiles\//.test(u.url))).toEqual([]);
  expect(m.lcp, "LCP").toBeLessThan(BUDGET.lcpMs);
  expect(m.cls, "CLS").toBeLessThan(BUDGET.cls);
  expect(m.inp, "INP").toBeLessThan(BUDGET.inpMs);
  expect(kb(net.bytes.Script), "initial JS KB").toBeLessThanOrEqual(BUDGET.jsKB);
  expect(kb(total(net)), "total transfer KB").toBeLessThanOrEqual(BUDGET.totalKB);
  await ctx.close();
});

test("the Ahmedabad list is usable at once; the map and tiles load only when asked for", async ({ browser, request }) => {
  test.setTimeout(150_000); // slow 4G plus 4x CPU slowdown, three navigations and a lazy map
  const { ctx, page, net } = await mobilePage(browser);
  await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
  await page.waitForTimeout(1500);
  const before = { js: kb(net.bytes.Script), total: kb(total(net)) };
  console.log("PERF ahmedabad@360 slow4g before map", JSON.stringify(before));
  expect(before.total, "total KB before map").toBeLessThanOrEqual(BUDGET.totalKB);
  expect(net.urls.filter((u) => /\/tiles\//.test(u.url))).toEqual([]);
  expect(await page.locator(".map canvas").count(), "no map canvas before it is asked for").toBe(0);
  // the list is clickable before any scroll
  const bopal = page.getByRole("link", { name: "Bopal", exact: true }).first();
  await expect(bopal).toBeVisible();
  await bopal.tap();
  await expect(page).toHaveURL(/\/gujarat\/ahmedabad\/bopal$/);
  await page.goBack();
  // ask for the map: the lazy chunk and (when the file exists) 206 range requests arrive
  await page.getByRole("button", { name: "Map", exact: true }).tap();
  await expect(page.locator('.map[data-ready="1"]')).toHaveCount(1, { timeout: 30_000 });
  expect(kb(net.bytes.Script) - before.js, "map JS arrives lazily").toBeGreaterThan(100);
  const haveTiles = (await request.head("/tiles/basemap.pmtiles")).status() === 200;
  if (haveTiles) {
    await expect.poll(() => net.urls.filter((u) => /\/tiles\/basemap\.pmtiles/.test(u.url) && u.status === 206).length, { timeout: 30_000 }).toBeGreaterThan(0);
  }
  await ctx.close();
});

test("negative control: with no observer installed the metrics check fails", async ({ browser }) => {
  const { ctx, page } = await mobilePage(browser, false);
  await page.goto("/gujarat/ahmedabad/bopal", { waitUntil: "load" });
  await expect(metrics(page)).rejects.toThrow();
  await ctx.close();
});
