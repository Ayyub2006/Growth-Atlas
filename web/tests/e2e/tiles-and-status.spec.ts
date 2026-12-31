import { expect, test } from "@playwright/test";

const PAGES = ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal"];

test("no request ever leaves our origin for map data (or anything else)", async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  const outside: string[] = [];
  page.on("request", (r) => {
    const u = r.url();
    if (/^(data|blob|about):/.test(u)) return;
    if (new URL(u).origin !== origin) outside.push(u);
  });
  for (const p of PAGES) {
    await page.goto(p, { waitUntil: "load" });
    await page.waitForLoadState("networkidle");
    await page.mouse.move(20, 20); // wake the map so its requests are in the log
    await page.mouse.move(80, 90);
    await page.waitForTimeout(2500);
  }
  expect(outside).toEqual([]);
});

test("the CSP allows only our own origin for images and connections", async ({ request }) => {
  const csp = (await request.get("/gujarat/ahmedabad")).headers()["content-security-policy"] ?? "";
  expect(csp).toContain("img-src 'self' data: blob:;");
  expect(csp).toContain("connect-src 'self';");
  expect(csp).not.toMatch(/https?:\/\//);
});

// /gujarat/ahmedabad draws the 2016 ward outlines (context), so without the basemap the note names them
const EXPLAIN = "Street map unavailable: showing the area points and ward outlines";

for (const width of [360, 1440]) {
  test(`with the basemap missing (404) the fallback is a designed state at ${width}px`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    const page = await ctx.newPage();
    const violations: string[] = [];
    page.on("console", (m) => { if (/content security policy|refused to (load|connect)/i.test(m.text())) violations.push(m.text()); });
    await page.route("**/tiles/basemap.pmtiles", (r) => r.fulfill({ status: 404, body: "not found" }));
    await page.goto("/gujarat/ahmedabad");
    await page.waitForLoadState("networkidle");
    await page.locator("#map").scrollIntoViewIfNeeded(); // the interactive map loads when it is on screen; the data wall now sits above it
    await page.mouse.move(20, 20);
    await page.mouse.move(80, 90);
    const mapBtn = page.getByRole("button", { name: "Map", exact: true });
    if (await mapBtn.isVisible()) await mapBtn.click(); // phones start on the list
    await expect(page.locator('.mapbox[data-basemap="none"]')).toHaveCount(1, { timeout: 20_000 });
    await expect(page.locator('.map[data-ready="1"]')).toHaveCount(1, { timeout: 20_000 });
    await expect(page.locator(".map canvas")).toBeVisible();
    await expect(page.getByText("Map unavailable", { exact: true })).toHaveCount(0);
    // the explanation sits above the map, readable
    const note = page.getByText(EXPLAIN);
    await expect(note).toBeVisible();
    expect((await note.boundingBox())!.y).toBeLessThan((await page.locator(".mapbox").boundingBox())!.y);
    // no BASEMAP credit when the basemap did not draw (heat-map point positions keep their own OSM credit)
    await expect(page.locator(".attrib").first()).not.toContainText("© OpenStreetMap contributors · Protomaps");
    await expect(page.locator(".attrib").first()).not.toContainText("Protomaps");
    await expect(page.locator(".attrib").first()).toContainText("DataMeet"); // the ward outlines keep their own credit
    expect(violations).toEqual([]);
    await ctx.close();
  });
}

test("maps credit OpenStreetMap only when the basemap drew; the placeholder boundary caveat never shows", async ({ page }) => {
  for (const p of ["/", "/gujarat", "/gujarat/ahmedabad"]) {
    await page.goto(p);
    await page.locator(".mapbox").first().scrollIntoViewIfNeeded(); // maps load lazily, near the viewport
    const a = page.locator(".attrib").first();
    await expect(a, p).toBeVisible();
    await expect(a, p).not.toContainText("Boundary source being verified");
    await expect(page.getByText(/^Street map unavailable/), p).toHaveCount(0); // never before a tile attempt
    await expect(a, p).not.toContainText("DataMeet");
  }
});

// ERR-003 (closed 2026-11-26): the board price cards carry the "About this range" disclosure again (components/atlas/PriceAbout).
test("why this status: Tab to the disclosure at 360px, Enter, and the reason is visible", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 800 } });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad/bopal");
  const summary = page.locator("#why-price > summary");
  const reason = page.locator("#why-price li").first();
  await expect(reason).toBeHidden();
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press("Tab");
    if (await summary.evaluate((el) => el === document.activeElement)) break;
  }
  await expect(summary).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(reason).toBeVisible();
  await expect(reason).toContainText(/price data|limited data|broad|vary widely|area measure/i); // brief, and never naming or counting sources
  await ctx.close();
});

// India "/" shows index figures and counts, no price range card, so it carries no range disclosure.
test("every price card on Gujarat, city and locality has the disclosure", async ({ request }) => {
  for (const p of PAGES.filter((x) => x !== "/")) {
    const body = await (await request.get(p)).text();
    expect(body, p).toMatch(/About this (range|status)/); // the disclosure's label: "range" when a range is shown, "status" otherwise
  }
});
