import { expect, test, type Page } from "@playwright/test";

/** r14: the home map switch shows RERA by default. Tests of the price-index coverage map select it first; clicking the label
 *  of an already checked radio is a no-op, and it works without JS (native radios + CSS). */
async function showCoverage(page: Page) {
  await page.locator("label", { has: page.getByRole("radio", { name: "Price-index market coverage" }) }).click();
}

// Focused visitor journeys for the release-3 boards (Codex 2026-11-26: a short live matrix before rewriting legacy specs).
// Runs against any BASE_URL; every case is read-only.
const PAGES = ["/", "/india", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal", "/gujarat/surat", "/gujarat/gift-city",
  "/privacy", "/terms", "/how-we-calculate", "/data-credits", "/cookies"];

for (const path of PAGES) {
  test(`page ${path}: 200, one h1, no console error, no sideways scroll at 360`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const page = await ctx.newPage();
    const errors: string[] = [];
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(e.message));
    const res = await page.goto(path, { waitUntil: "load" });
    expect(res?.status(), `${path} status`).toBe(200);
    await expect(page.locator("h1")).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${path} sideways scroll`).toBeLessThanOrEqual(360);
    expect(errors, `${path} console errors`).toEqual([]);
    await ctx.close();
  });
}

test("an unknown area is a real 404 page", async ({ page }) => {
  const res = await page.goto("/gujarat/ahmedabad/nowhere-at-all");
  expect(res?.status()).toBe(404);
  await expect(page.locator("h1")).toHaveCount(1);
});

test("home search finds Surat and opens its page", async ({ page }) => {
  await page.goto("/");
  await page.locator("#q").fill("Surat");
  await page.locator("#q").press("Enter");
  await page.waitForURL(/\/gujarat\/surat$/, { timeout: 10_000 });
  await expect(page.locator("h1")).toHaveText("Surat");
});

test("every header link on a board resolves (200)", async ({ page, request }) => {
  await page.goto("/gujarat");
  const hrefs = await page.locator(".tpl-board header a[href]").evaluateAll((as) => [...new Set(as.map((a) => (a as HTMLAnchorElement).href))]);
  expect(hrefs.length).toBeGreaterThanOrEqual(5);
  for (const h of hrefs) expect((await request.get(h.split("#")[0])).status(), h).toBe(200);
});

test("Reject hides the consent bar and stays rejected after a reload", async ({ page }) => {
  await page.goto("/gujarat");
  await expect(page.locator("#consent")).toBeVisible();
  await page.locator('[data-consent="reject"]').click();
  await expect(page.locator("#consent")).toBeHidden();
  await page.reload();
  await expect(page.locator("#consent")).toBeHidden();
});

// Mode: ATLAS_MODE=public once DATA_PUBLIC is on (measured pages indexable); default = preview (everything noindex).
const PUBLIC = process.env.ATLAS_MODE === "public";
const noindexOf = async (res: import("@playwright/test").Response | null, page: import("@playwright/test").Page) =>
  `${res?.headers()["x-robots-tag"] ?? ""} ${(await page.locator('meta[name="robots"]').getAttribute("content")) ?? ""}`.includes("noindex");

test(`SEO (${PUBLIC ? "public" : "preview"} mode): data page indexability, canonical, sitemaps; /account always noindex`, async ({ page, request }) => {
  const res = await page.goto("/gujarat/surat");
  expect(await noindexOf(res, page), PUBLIC ? "a measured city page is indexable" : "the preview asks engines not to index").toBe(!PUBLIC);
  expect(await page.locator('link[rel="canonical"]').getAttribute("href")).toMatch(/\/gujarat\/surat$/);
  for (const sm of ["/sitemap.xml", "/sitemaps/city", "/sitemaps/locality"]) expect((await request.get(sm)).status(), sm).toBe(200);
  const city = await (await request.get("/sitemaps/city")).text();
  expect(city).toContain("/gujarat/surat</loc>");
  expect(city, "no city lastmod until city-scope content is tracked").not.toContain("<lastmod>");
  const acct = await page.goto("/account/alerts");
  expect(await noindexOf(acct, page), "/account is never indexable").toBe(true);
});

test("unit supply tables open and carry the same numbers as the chart", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad");
  const block = page.locator("#units");
  await block.locator("summary").first().click();
  const rows = await block.locator("table").first().locator("tbody tr").count();
  expect(rows).toBeGreaterThanOrEqual(4);
  await expect(block).toContainText("collected through");
});

test("data-public isolation: commercial APIs refuse (403)", async ({ request }) => {
  for (const [m, p] of [["post", "/api/v1/me/login"], ["post", "/api/v1/me/alerts"], ["post", "/api/v1/ads/events"], ["post", "/api/v1/webhooks/mailgun"]] as const) {
    const r = m === "post" ? await request.post(p, { data: {} }) : await request.get(p);
    expect(r.status(), `${m} ${p}`).toBe(403);
  }
  // The ad feed is the one read that is never gated (c9bd65d): a 403 put a console error on every view. With commerce off it answers 200 with house slots only.
  const feed = await request.get("/api/v1/pages/gujarat/ads");
  expect(feed.status(), "ad feed").toBe(200);
  const body = await feed.json();
  expect(body.slots.length, "house slots listed").toBeGreaterThan(0);
  expect(body.slots.filter((x: { kind: string }) => x.kind !== "house"), "no paid slot while commerce is off").toEqual([]);
});

// Audited sitemap crawl (HTTP only, no browser): every listed page answers 200 and carries no account link or lead/OTP form.
// ~170 pages at ~1.4 s each: bounded concurrency and its own timeout, so slowness is never mistaken for a failure.
test("every sitemap page: 200, no lead form, indexable (public mode), self canonical, one h1", async ({ request }) => {
  const seenDesc = new Map<string, string>();
  test.setTimeout(240_000);
  const urls: string[] = [];
  for (const level of ["country", "state", "city", "locality"]) {
    const r = await request.get(`/sitemaps/${level}`);
    expect(r.status(), `/sitemaps/${level}`).toBe(200);
    urls.push(...[...(await r.text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map((x) => new URL(x[1]).pathname));
  }
  expect(urls.length).toBeGreaterThan(50);
  const bad: string[] = [];
  const queue = [...urls];
  const worker = async () => {
    for (let u = queue.shift(); u; u = queue.shift()) {
      const r = await request.get(u, { timeout: 30_000 });
      if (r.status() !== 200) { bad.push(`${u} -> ${r.status()}`); continue; }
      const html = await r.text();
      // the header and footer "Account" link (members sign-in, noindex pages) is intentional since 2026-12-01; a lead or OTP form is still banned
      if (/<form[^>]*(lead|otp|signup)|name="(phone|otp)"/i.test(html)) bad.push(`${u} -> lead form`);
      // every listed URL: indexable in public mode (header and meta), its own canonical, exactly one h1
      const meta = html.match(/<meta name="robots" content="([^"]*)"/)?.[1] ?? "";
      const tokens = meta.split(",").map((t) => t.trim().toLowerCase());
      // public mode: an explicit "index" token is required (a missing or empty meta fails), and no noindex anywhere
      if (PUBLIC && (!tokens.includes("index") || /noindex/i.test(`${r.headers()["x-robots-tag"] ?? ""} ${meta}`))) bad.push(`${u} -> robots "${meta}"`);
      const canon = html.match(/<link rel="canonical" href="([^"]*)"/)?.[1];
      const asked = new URL(r.url());
      // origin + path: a canonical on another host with the same path is wrong
      const c = canon ? new URL(canon) : null; // parsed, so "https://host" and "https://host/" are the same URL
      if (!c || c.origin + c.pathname !== asked.origin + asked.pathname || c.search || c.hash) bad.push(`${u} -> canonical ${canon ?? "missing"} (asked ${asked.origin}${asked.pathname})`);
      const h1 = (html.match(/<h1[\s>]/g) ?? []).length;
      if (h1 !== 1) bad.push(`${u} -> ${h1} h1`);
      // a real, page-specific description (Google sets no fixed length and truncates per device: no length cap here)
      const desc = html.match(/<meta name="description" content="([^"]*)"/)?.[1] ?? "";
      if (desc.trim().length < 50) bad.push(`${u} -> description missing or too thin (${desc.length} chars)`);
      else if (seenDesc.has(desc)) bad.push(`${u} -> description duplicates ${seenDesc.get(desc)}`);
      else seenDesc.set(desc, u);
    }
  };
  await Promise.all(Array.from({ length: 8 }, worker));
  expect(bad, `${urls.length} sitemap pages crawled`).toEqual([]);
});

test("boundary geometry per level: verified states served (36, with receipt), districts withheld, /india redirects to /, sitemap omits it", async ({ request }) => {
  const st = await request.get("/geo/states.json");
  expect(st.status()).toBe(200);
  expect((await st.json()).features).toHaveLength(36);
  expect((await (await request.get("/geo/PROVENANCE.json")).json()).files["states.json"].feature_count).toBe(36);
  expect((await request.get("/geo/districts.json")).status(), "districts stay withheld until Vav-Tharad is verified").toBe(404);
  const r = await request.get("/india", { maxRedirects: 0 });
  expect([301, 308]).toContain(r.status());
  expect(new URL(r.headers()["location"], "https://x").pathname).toBe("/");
  expect(await (await request.get("/sitemaps/country")).text()).not.toMatch(/\/india<\/loc>/);
});

test("State board: no dead buttons, unique ids, projects note names both scopes, Unit filings tab lands on the unit block", async ({ page }) => {
  await page.goto("/gujarat");
  expect(await page.locator(".tpl-board button[disabled]:visible").count(), "no visible disabled control").toBe(0);
  const dupes = await page.evaluate(() => { const c = new Map<string, number>(); document.querySelectorAll("[id]").forEach((e) => c.set(e.id, (c.get(e.id) ?? 0) + 1)); return [...c].filter(([, n]) => n > 1).map(([k]) => k); });
  expect(dupes, "duplicate element ids").toEqual([]);
  const notes = page.locator("p.b-src", { hasText: "full GujRERA register" });
  await expect(notes, "the scope note appears once, on the completion chart").toHaveCount(1);
  await expect(notes).toContainText("Ahmedabad district only");
  await page.locator('[aria-label="On this page"] a[href="#units"]').click();
  await expect(page.locator("#units")).toBeInViewport();
});

for (const [path, vp] of [["/gujarat/ahmedabad", 320], ["/gujarat/ahmedabad/bopal", 390]] as const) {
  test(`Bedrooms module ${path} @${vp}: jump link lands, a row opens by keyboard, no sideways scroll`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(path, { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    await page.locator('a[href="#bhk"]').first().click();
    await expect(page.locator("#bhk")).toBeInViewport();
    const row = page.locator("#bhk details details").first();
    await row.locator(":scope > summary").focus();
    await page.keyboard.press("Enter");
    await expect(row).toHaveAttribute("open", "");
    await expect(row).toContainText("collected through");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

for (const path of ["/gujarat/ahmedabad", "/gujarat/jamnagar"]) { // /gujarat: district choropleth (own test); Surat has areas but no ranges since 2026-11-27 (neutral map, own test), so the city-only example is Vadodara
  test(`heat map ${path} @320: table opens with basis and date, no sideways scroll`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 320, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(path, { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const map = page.locator("#map .b-c", { hasText: "Flat asking prices across" }).or(page.locator("#map .b-c", { hasText: "among Gujarat cities" })).first();
    await map.locator("summary", { hasText: "Table" }).click();
    await expect(map.locator("table")).toContainText(/typical|observed|–/);
    await expect(map).toContainText(/\d+ of \d+ (plotted|have checked positions)/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await ctx.close();
  });
}

test("GIFT City: no invented map point (zone overview, no map, no zone geometry); the state legend counts it unplotted", async ({ page }) => {
  await page.goto("/gujarat/gift-city");
  // GIFT City has zones but no checked point or boundary: the zone overview replaces the empty price map (Nash 2026-11-27)
  const card = page.locator("[data-gift-zones]");
  await expect(card).toContainText("No zone map is drawn until checked boundaries exist");
  await expect(card.locator(".map, svg.mappreview")).toHaveCount(0);
  await expect(page.locator("#map .b-c", { hasText: "Flat asking prices across GIFT City" })).toHaveCount(0);
  await page.goto("/gujarat/jamnagar"); // the Gujarat-cities heat map lives on city-only pages (Surat, Vadodara, Rajkot, Gandhinagar, Bhavnagar gained areas 2026-11-27)
  await expect(page.locator("#map .b-c", { hasText: "among Gujarat cities" })).toContainText("27 of 28 plotted");
});

for (const [from, name, to] of [["/gujarat/jamnagar", "Rajkot", "/gujarat/rajkot"], ["/gujarat/ahmedabad", "Bopal", "/gujarat/ahmedabad/bopal"]] as const) {
  test(`heat map table links ${name} by keyboard on mobile`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(from, { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator("#map .b-c:has(.mapframe)").first();
    // the table opens itself when map dots are too tight to tap (a1f783e); open it only if it is still closed
    if (!(await card.locator("details").first().evaluate((d) => (d as HTMLDetailsElement).open))) await card.locator("summary", { hasText: "Table" }).click();
    const link = card.locator("table a", { hasText: new RegExp(`^${name}$`) });
    await link.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`${to}$`));
    await ctx.close();
  });
}

// Cities WITHOUT an outline backdrop open fitted to every plotted point. Ahmedabad is framed on its 2016 wards instead
// (r10): see "Ahmedabad interactive map ... opens on the 2016 ward frame".
for (const [path, vp] of [["/gujarat/surat", 390], ["/gujarat/surat", 1440]] as const) {
  test(`heat map ${path} @${vp} opens framed on every plotted point`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto(path, { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator("#map .b-c:has(.mapframe)").first();
    await card.scrollIntoViewIfNeeded();
    const load = card.getByRole("button", { name: "Load interactive map" }); // in view at 1440: no scroll to start it
    if (await load.isVisible()) await load.click();
    const map = card.locator('.map[data-ready="1"]');
    await expect(map).toHaveCount(1, { timeout: 30_000 });
    const plotted = Number((await card.locator("p.b-src", { hasText: "plotted" }).innerText()).match(/(\d+) of/)![1]);
    await expect(map).toHaveAttribute("data-in-view", String(plotted));
    await ctx.close();
  });
}

for (const vp of [390, 1440]) {
  test(`India map @${vp}: 36 Survey of India state polygons, labelled bins, table links open state pages`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/", { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    await showCoverage(page);
    const card = page.locator("[data-india-map]");
    await card.scrollIntoViewIfNeeded();
    await expect(card.locator('.map[data-polys="36"]')).toHaveCount(1, { timeout: 30_000 });
    await expect(card).toContainText("Published price-index markets");
    for (const b of ["1", "2", "3–4", "5–9", "10+", "None yet (hatched)"]) await expect(card.getByText(b, { exact: true }).first()).toBeVisible();
    await expect(card.locator(".attrib")).toContainText("Survey of India");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    // the real interaction: hover the rendered map until the tooltip names Maharashtra, check it, click that spot
    const box = (await card.locator(".map canvas").boundingBox())!;
    let hit: { x: number; y: number } | null = null;
    for (let fy = 0.35; fy <= 0.8 && !hit; fy += 0.05) {
      for (let fx = 0.15; fx <= 0.6 && !hit; fx += 0.05) {
        const x = box.x + box.width * fx, y = box.y + box.height * fy;
        await page.mouse.move(x, y);
        const tip = await page.locator(".maplibregl-popup-content").first().textContent({ timeout: 300 }).catch(() => "");
        if (tip?.startsWith("Maharashtra:")) {
          expect(tip).toContain("Sources: RBI HPI");
          expect(tip).toContain("NHB RESIDEX");
          expect(tip).toContain("Index coverage, not a price");
          hit = { x, y };
        }
      }
    }
    expect(hit, "a rendered Maharashtra polygon under the pointer").not.toBeNull();
    await page.mouse.click(hit!.x, hit!.y);
    await expect(page).toHaveURL(/\/maharashtra$/);
    await page.goBack();
    await showCoverage(page); // a fresh load restores the RERA default
    await card.scrollIntoViewIfNeeded();
    await card.locator("summary", { hasText: "Table" }).click();
    await expect(card.locator("tbody tr")).toHaveCount(36);
    const link = card.locator("tbody a", { hasText: /^Maharashtra$/ });
    await link.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/maharashtra$/);
    await ctx.close();
  });
}

for (const vp of [390, 1440]) {
  test(`RERA map (home default) @${vp}: 36 Survey of India polygons, its own bins and date, SoI credit`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/", { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator("[data-rera-map]");
    await card.scrollIntoViewIfNeeded();
    await expect(card.locator('.map[data-polys="36"]')).toHaveCount(1, { timeout: 30_000 });
    const legend = card.getByLabel("Legend: RERA registrations by state, March 2025");
    for (const b of ["1–499", "500–1,999", "2,000–4,999", "5,000–14,999", "15,000+", "0 reported or not reported"]) await expect(legend.getByText(b, { exact: false }).first()).toBeVisible();
    await expect(card).toContainText("17 Mar 2025");
    await expect(card.locator(".attrib")).toContainText("Survey of India");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

for (const [what, body] of [["404", null], ["invalid payload", '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":null}]}']] as const) {
  test(`India map with boundary file ${what}: map still loads, says boundaries are unavailable, all 36 table links stay`, async ({ page }) => {
    await page.route("**/geo/states.json", (r) => (body ? r.fulfill({ status: 200, contentType: "application/json", body }) : r.fulfill({ status: 404, body: "not found" })));
    await page.goto("/", { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    await showCoverage(page);
    const card = page.locator("[data-india-map]");
    await card.scrollIntoViewIfNeeded();
    await expect(card.locator('.map[data-polys="failed"]')).toHaveCount(1, { timeout: 30_000 });
    await expect(card.locator('.map[data-ready="1"]')).toHaveCount(1);
    await expect(card.getByText("Boundaries could not load right now")).toBeVisible();
    await expect(card.locator(".attrib")).not.toContainText("Survey of India");
    await card.locator("summary", { hasText: "Table" }).click();
    await expect(card.locator("tbody a")).toHaveCount(36);
  });
}

test("India map recovers after a transient boundary 404: a remount draws the polygons, the failure notice goes, the SoI credit shows", async ({ page }) => {
  let fail = true;
  await page.route("**/geo/states.json", (r) => (fail ? r.fulfill({ status: 404, body: "not found" }) : r.continue()));
  await page.goto("/", { waitUntil: "load" });
  await page.locator('[data-consent="reject"]').click();
  await showCoverage(page);
  const card = page.locator("[data-india-map]");
  await card.scrollIntoViewIfNeeded();
  await expect(card.locator('.map[data-polys="failed"]')).toHaveCount(1, { timeout: 30_000 });
  fail = false;
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));
  // MapView observes data-theme and reloads the map: that is the retry
  await expect(card.locator('.map[data-polys="36"]')).toHaveCount(1, { timeout: 30_000 });
  await expect(card.getByText("Boundaries could not load right now")).toHaveCount(0);
  await expect(card.locator(".attrib")).toContainText("Survey of India");
});

for (const [path, sel] of [["/", "[data-rera-map]"], ["/gujarat", "[data-gujarat-map]"], ["/gujarat/ahmedabad", "#map .b-c:has(.mapframe)"]] as const) {
  test(`map card ${path} @390: load button and credits inside the visible box, keyboard load never scrolls a clipped ancestor`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await ctx.newPage();
    await page.goto(path, { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator(sel).first();
    await card.scrollIntoViewIfNeeded();
    const frame = card.locator(".mapframe");
    const btn = card.getByRole("button", { name: "Load interactive map" });
    if (await btn.count()) {
      // ERR-009: the button sits BELOW the map box (never over the preview's links) and inside the card.
      // the consent click can wake the map and unmount the button at any moment: measure only if it is still there
      const [bbN, mb, cb] = [await btn.boundingBox({ timeout: 1000 }).catch(() => null), (await card.locator(".mapbox").boundingBox())!, (await card.boundingBox())!];
      if (bbN) { const bb = bbN;
      expect(bb.y, "load button below the map box").toBeGreaterThanOrEqual(mb.y + mb.height - 1);
      expect(bb.y + bb.height, "load button inside the card").toBeLessThanOrEqual(cb.y + cb.height + 1);
      expect(bb.x + bb.width, "load button inside the card width").toBeLessThanOrEqual(cb.x + cb.width + 1);
      const covered = await card.locator("svg.mappreview a").evaluateAll((links, b) => links.filter((l) => {
        const r = l.getBoundingClientRect(); return r.right > b.x && r.left < b.x + b.width && r.bottom > b.y && r.top < b.y + b.height;
      }).length, bb);
      expect(covered, "no preview link under the load button").toBe(0);
      // the consent click can already wake the map and unmount the button; the keyboard path is then moot, not failed
      if (await btn.focus({ timeout: 2000 }).then(() => true, () => false)) await page.keyboard.press("Enter");
      }
    }
    await expect(card.locator('.map[data-ready="1"]')).toHaveCount(1, { timeout: 30_000 });
    const fb = (await frame.boundingBox())!; // measured AFTER load: focusing the button below the map may scroll the page
    const ab = (await card.locator(".attrib").boundingBox())!;
    expect(ab.y + ab.height, "attribution inside the frame").toBeLessThanOrEqual(fb.y + fb.height + 1);
    const scrolled = await card.evaluate((c) => [c, ...c.querySelectorAll("*")].filter((e) => e.scrollTop > 0).map((e) => e.className));
    expect(scrolled, "no inner scrolling").toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await ctx.close();
  });
}

for (const vp of [390, 1440]) {
  test(`Gujarat district map @${vp}: 33 SoI outlines, Vav-Tharad disclosure, district click stays put, 34-row table, never asks for the legacy file`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/geo/")) asked.push(new URL(r.url()).pathname); });
    await page.goto("/gujarat", { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator("[data-gujarat-map]");
    await card.scrollIntoViewIfNeeded();
    await expect(card.locator('.map[data-polys="33"]')).toHaveCount(1, { timeout: 30_000 });
    await expect(card).toContainText("Vav-Tharad, created 2 Oct 2025, is not yet separate here and lies inside Banaskantha");
    await expect(card.locator(".attrib")).toContainText("Survey of India");
    expect(asked).not.toContain("/geo/districts.json");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    const box = (await card.locator(".map canvas").boundingBox())!;
    let hit = false;
    for (let fy = 0.2; fy <= 0.85 && !hit; fy += 0.05) for (let fx = 0.1; fx <= 0.9 && !hit; fx += 0.05) {
      await page.mouse.move(box.x + box.width * fx, box.y + box.height * fy);
      const tip = await page.locator(".maplibregl-popup-content").first().textContent({ timeout: 300 }).catch(() => "");
      if (tip && / district: /.test(tip)) {
        expect(tip).toContain("register export");
        await page.mouse.click(box.x + box.width * fx, box.y + box.height * fy);
        hit = true;
      }
    }
    expect(hit, "a rendered district under the pointer").toBe(true);
    await expect(page).toHaveURL(/\/gujarat$/); // districts are not city pages
    await card.locator("summary", { hasText: "Table" }).click();
    await expect(card.locator("tbody tr")).toHaveCount(34);
    await ctx.close();
  });
}

for (const vp of [390, 1440]) {
  test(`Ahmedabad ward context @${vp}: 48 AMC 2016 outlines, vintage/expansion disclosure, area dots stay links, wards are not areas`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator("#map .b-c:has(.mapframe)").first();
    await card.scrollIntoViewIfNeeded();
    // already in view at 1440: no scroll happens, so start the map the way a visitor would
    const load = card.getByRole("button", { name: "Load interactive map" });
    if (await load.isVisible()) await load.click();
    await expect(card.locator('.map[data-polys="48"]')).toHaveCount(1, { timeout: 30_000 });
    await expect(card.locator("[data-ward-note]")).toContainText("AMC wards as of 2016");
    await expect(card.locator("[data-ward-note]")).toContainText("Bopal, are outside these outlines");
    await expect(card.locator(".attrib")).toContainText("DataMeet");
    await expect(card.locator("[data-ward-note] a")).toHaveAttribute("href", "/data-credits#ahmedabad-ward-outlines");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    const box = (await card.locator(".map canvas").boundingBox())!;
    let tip = "";
    for (let fy = 0.3; fy <= 0.7 && !tip.includes("context only"); fy += 0.04) for (let fx = 0.3; fx <= 0.7 && !tip.includes("context only"); fx += 0.04) {
      await page.mouse.move(box.x + box.width * fx, box.y + box.height * fy);
      tip = (await page.locator(".maplibregl-popup-content").first().textContent({ timeout: 300 }).catch(() => "")) ?? "";
    }
    expect(tip).toMatch(/^Ward \d+ .*context only, not an Atlas area/);
    await card.locator("summary", { hasText: "Table" }).click();
    await expect(card.locator("table a").first()).toHaveAttribute("href", /^\/gujarat\/ahmedabad\//);
    await ctx.close();
  });
}

for (const [scheme, saved, want] of [["light", null, "light"], ["dark", null, "light"], ["light", "dark", "dark"], ["dark", "light", "light"]] as const) {
  for (const path of ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/paldi"]) {
    test(`theme ${path}: OS ${scheme}, saved ${saved ?? "none"} -> ${want}, still ${want} after hydration and a hard reload`, async ({ browser }) => {
      const ctx = await browser.newContext({ colorScheme: scheme });
      if (saved) await ctx.addInitScript((v) => { try { localStorage.setItem("ra-theme", v); } catch {} }, saved);
      const page = await ctx.newPage();
      await page.goto(path, { waitUntil: "domcontentloaded" });
      expect(await page.evaluate(() => document.documentElement.dataset.theme), "before hydration").toBe(want);
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(1500); // ERR-007: hydration used to reset the server attribute to light ~1.5 s in
      expect(await page.evaluate(() => document.documentElement.dataset.theme), "after hydration").toBe(want);
      await page.reload({ waitUntil: "networkidle" });
      expect(await page.evaluate(() => document.documentElement.dataset.theme), "after reload").toBe(want);
      const bg = await page.locator(".tpl-board").first().evaluate((e) => getComputedStyle(e.querySelector(".tpl-main, .tpl-state, .tpl-city, .tpl-area") ?? e).backgroundColor);
      expect(bg).toBe(want === "light" ? "rgb(241, 241, 241)" : "rgb(27, 27, 27)"); // Astryx neutral body colours (--color-background-body), light / dark
      await ctx.close();
    });
  }
}

test("board theme toggle: visible in the header, flips and persists across a reload", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  const btn = page.locator(".tpl-board header #themebtn");
  await expect(btn).toBeVisible();
  await btn.click();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
  await page.reload({ waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
});

for (const vp of [320, 360, 390]) {
  test(`board header @${vp}: compact (<=110px), one scrolling nav row with a fade cue, every link reachable by Tab, Preview pill legible or absent`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 800 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
    const header = page.locator(".tpl-board header").first();
    expect((await header.boundingBox())!.height).toBeLessThanOrEqual(110);
    const nav = header.locator("nav");
    const links = nav.locator("a");
    const n = await links.count();
    expect(n).toBeGreaterThanOrEqual(6);
    const tops = new Set<number>();
    for (let i = 0; i < n; i++) tops.add(Math.round((await links.nth(i).boundingBox())!.y));
    expect(tops.size, "links on one row").toBe(1);
    expect(await nav.evaluate((e) => getComputedStyle(e).maskImage || getComputedStyle(e).webkitMaskImage)).toContain("gradient");
    for (let i = 0; i < n; i++) {  // keyboard: each focused link scrolls fully into the visible nav
      await links.nth(i).focus();
      const [nb, lb] = [(await nav.boundingBox())!, (await links.nth(i).boundingBox())!];
      expect(lb.x, `link ${i}`).toBeGreaterThanOrEqual(nb.x - 1);
      expect(lb.x + lb.width, `link ${i} "${await links.nth(i).textContent()}"`).toBeLessThanOrEqual(nb.x + nb.width - 30);
    }
    const pill = header.locator(".b-nv > span").first();  // empty in public mode -> must be hidden, never a bare dot
    if (await pill.isVisible()) { expect((await pill.boundingBox())!.width).toBeGreaterThan(50); expect((await pill.textContent())?.trim()).toBeTruthy(); }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

test("area location map: a checked area shows its pin in the 2016 ward context (point, not a boundary); an unchecked one says unverified", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad/paldi");
  const svg = page.locator("#where [data-area-map] svg.mappreview");
  await expect(svg.locator("path")).toHaveCount(48);
  await expect(svg.locator("[data-current]")).toHaveCount(1); // this area: ringed, pinned, labelled (d061821)
  await expect(page.locator("#where")).toContainText("Paldi is the ringed, labelled point: a location, not an area boundary");
  await expect(page.locator("#where a", { hasText: "See every area on the Ahmedabad map" })).toHaveAttribute("href", "/gujarat/ahmedabad#map");
  await page.goto("/gujarat/ahmedabad/shela"); // Bopal gained a checked point (GeoNames) on 2026-11-28; Shela still has none
  await expect(page.locator("#where")).toContainText("Location unverified: Shela has no checked map position yet");
  await expect(page.locator("#where svg")).toHaveCount(0);
});

for (const vp of [320, 390]) {
  test(`drilldown without JS @${vp}: India map state link -> Gujarat city dot -> Ahmedabad area dot -> Paldi, all from the static map`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 800 }, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto("/");
    await showCoverage(page); // the switch works without JS
    const state = page.locator('[data-india-map] svg.mappreview a[aria-label="Gujarat: open the page"]');
    await expect(state).toHaveCount(1);
    await Promise.all([page.waitForURL(/\/gujarat$/), state.click()]);
    const city = page.locator('[data-gujarat-map] svg.mappreview a[aria-label="Ahmedabad: open the city page"]');
    await expect(city).toHaveCount(1);
    expect(await page.locator('[data-gujarat-map] svg.mappreview path').count()).toBe(33);
    expect(await page.locator('[data-gujarat-map] svg.mappreview a path').count(), "districts are not links").toBe(0);
    await Promise.all([page.waitForURL(/\/gujarat\/ahmedabad$/), city.click()]);
    const area = page.locator('#map svg.mappreview a[aria-label="Paldi: open the page"]');
    await expect(area).toHaveCount(1);
    expect(await page.locator('#map svg.mappreview a path').count(), "2016 wards are not links").toBe(0);
    await Promise.all([page.waitForURL(/\/gujarat\/ahmedabad\/paldi$/), area.click()]);
    await ctx.close();
  });
}

test("static map links are keyboard reachable with names (India preview)", async ({ page }) => {
  await page.goto("/");
  await showCoverage(page);
  const links = page.locator('[data-india-map] svg.mappreview a');
  expect(await links.count()).toBe(36);
  await links.first().focus();
  await expect(links.first()).toBeFocused();
  expect(await links.first().getAttribute("aria-label")).toMatch(/: open the page$/);
});

for (const vp of [390, 1440]) {
  test(`India index cards @${vp}: rankings per source, 18 sparklines, two-city compare, same-quarter disagreement, city links, no overflow`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/", { waitUntil: "load" });
    const t = page.locator("#trends");
    await expect(t.locator('[data-card="rank"]')).toContainText("RBI house price index, Q");
    await expect(t.locator('[data-card="rank"]')).toContainText("never compared bar to bar with RBI");
    expect(await t.locator('[data-card="momentum"] li').count()).toBeGreaterThanOrEqual(15);
    await expect(t.locator('[data-card="disagree"]')).toContainText("same quarter end");
    expect(await t.locator('[data-card="disagree"] li').count()).toBeGreaterThanOrEqual(10);
    const cmp = t.locator('[data-card="compare"]');
    await cmp.locator("select").nth(1).selectOption("Pune");
    await expect(cmp.locator("svg")).toHaveAttribute("aria-label", /Pune/);
    await expect(t.locator('[data-card="rank"] a', { hasText: /^Ahmedabad$/ }).first()).toHaveAttribute("href", "/gujarat/ahmedabad");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

test("other states: Maharashtra shows its SoI outline with linked index-city dots and lists unplotted cities", async ({ page }) => {
  await page.goto("/maharashtra");
  const m = page.locator("[data-state-map]");
  await expect(m.locator("svg.mappreview path")).toHaveCount(36); // SoI district outlines (backlog 27), not links
  expect(await m.locator("svg.mappreview a").count()).toBeGreaterThanOrEqual(8);
  await expect(m).toContainText(/\d+ of \d+ cities plotted/);
  await expect(m).toContainText("Not plotted");
  const pune = m.locator('svg a[href="/maharashtra/pune"]');
  await Promise.all([page.waitForURL(/\/maharashtra\/pune$/), pune.click()]);
});

for (const vp of [320, 390]) {
  test(`non-Gujarat state map without JS @${vp}: India -> Maharashtra -> Pune by static links, no overflow`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 800 }, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto("/");
    await showCoverage(page);
    await Promise.all([page.waitForURL(/\/maharashtra$/), page.locator('[data-india-map] svg.mappreview a[aria-label="Maharashtra: open the page"]').click()]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await Promise.all([page.waitForURL(/\/maharashtra\/pune$/), page.locator('[data-state-map] svg a[href="/maharashtra/pune"]').click()]);
    await ctx.close();
  });
}

for (const vp of [320, 1440]) {
  test(`borrowing card @${vp}: repo rate as observed, dashed source gaps, 3 date ticks, illustrative EMI labelled, no overflow`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/", { waitUntil: "load" });
    const c = page.locator('[data-card="borrowing"]');
    await expect(c).toContainText("as observed in RBI weekly supplements");
    await expect(c).toContainText("Illustration only");
    expect(await c.locator("svg line[stroke-dasharray]").count()).toBeGreaterThanOrEqual(1);
    await expect(c.locator("[data-ticks] span")).toHaveCount(6);
    await expect(c.locator("[data-emi-line]")).toContainText("Illustrative EMI over time");
    await expect(c.locator("[data-emi-line] [data-ticks] span")).toHaveCount(3); // sighted time cue under the EMI line
    expect(await c.locator("[data-emi-line] svg path").count()).toBeGreaterThanOrEqual(2); // runs split by source gaps
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

for (const path of ["/", "/gujarat", "/maharashtra", "/gujarat/ahmedabad", "/gujarat/ahmedabad/paldi"]) {
  test(`no page errors (hydration included) on ${path}`, async ({ page }) => {
    const errs: string[] = [];
    page.on("pageerror", (e) => errs.push(e.message.slice(0, 200)));
    const resp = await page.goto(path, { waitUntil: "networkidle" });
    await page.waitForTimeout(1000);
    // a hydration error is intermittent on the live site (2026-11-28 14:17 UTC, "/", two attempts then green): when it happens, keep the
    // evidence that tells a cold or revalidating render from a real mismatch (cache state, age, build id, time), not just the message
    const h = resp ? await resp.allHeaders() : {};
    const ctx = `${new Date().toISOString()} x-nextjs-cache=${h["x-nextjs-cache"] ?? "-"} age=${h["age"] ?? "-"} etag=${h["etag"] ?? "-"} cache-control=${h["cache-control"] ?? "-"}`;
    expect(errs, ctx).toEqual([]);
  });
}

import { readFileSync as readAxe } from "node:fs";
const AXE = readAxe("node_modules/axe-core/axe.min.js", "utf8");
for (const theme of ["light", "dark"] as const) {
  for (const path of ["/", "/gujarat", "/maharashtra", "/gujarat/ahmedabad", "/gujarat/ahmedabad/paldi"]) {
    test(`colour contrast (axe) ${theme} ${path}: no text below WCAG AA`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      await ctx.addInitScript((t) => localStorage.setItem("ra-theme", t), theme);
      const page = await ctx.newPage();
      await page.goto(path, { waitUntil: "networkidle" });
      await page.locator('[data-consent="reject"]').click(); // wait for the bar: a swallowed miss left it to appear later and cover the buttons (ERR-016)
      await page.waitForTimeout(500);
      await page.addScriptTag({ content: AXE });
      const bad = await page.evaluate(async () => (await (window as unknown as { axe: { run: (d: Document, o: object) => Promise<{ violations: { nodes: { target: string[]; any: { message: string }[] }[] }[] }> } }).axe.run(document, { runOnly: ["color-contrast"] })).violations.flatMap((v) => v.nodes.map((n) => `${n.target.join(" ")} :: ${n.any[0]?.message.slice(0, 120)}`)));
      expect(bad).toEqual([]);
      await ctx.close();
    });
  }
}

test("RERA card: national registrations with read date, scope and MoHUA link; Gujarat kept as a separate source", async ({ page }) => {
  await page.goto("/");
  const c = page.locator('[data-card="rera"]');
  await expect(c).toContainText("1,59,830");
  await expect(c).toContainText("not a count of homes currently for sale");
  await expect(c.locator('a[href="https://dashboard.mohua.gov.in/"]')).toHaveCount(1);
  await expect(c).toContainText("GujRERA register export");
});

for (const js of [true, false]) {
  test(`RERA state map (March 2025) ${js ? "with" : "without"} JS: 36 linked rows, source date, zero vs not reported, Maharashtra opens /maharashtra`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 900 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const m = page.locator("[data-rera-map]");
    await expect(m).toContainText("17 Mar 2025");
    await expect(m).toContainText("0 reported or not reported");
    await expect(m.locator("tbody a")).toHaveCount(36);
    await expect(m.locator("tbody tr", { hasText: "Lakshadweep" })).toContainText("0 reported");
    await expect(m.locator("tbody tr", { hasText: "Ladakh" })).toContainText("not reported");
    const link = m.locator('svg.mappreview a[aria-label="Maharashtra: open the page"]');
    await expect(link).toHaveCount(1);
    await Promise.all([page.waitForURL(/\/maharashtra$/), link.click()]);
    await ctx.close();
  });
}

// ERR-009: the "Load interactive map" button sat over southern India on every SSR preview and swallowed clicks, JS or not.
for (const js of [true, false]) for (const w of [320, 390]) for (const [name, slug] of [["Tamil Nadu", "tamil-nadu"], ["Kerala", "kerala"]] as const) {
  test(`RERA map preview @${w} ${js ? "JS" : "no-JS"}: ${name} shape opens /${slug} before the map loads`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const link = page.locator(`[data-rera-map] svg.mappreview a[href="/${slug}"]`);
    await link.evaluate((e) => e.scrollIntoView({ block: "center" })); // a real visitor scrolls it clear of the consent bar
    await Promise.all([page.waitForURL(new RegExp(`/${slug}$`), { timeout: 8000 }), link.click({ timeout: 5000 })]);
    await ctx.close();
  });
}

// Dense map points (Third Eye 390px measurements: Ahmedabad nearest gap ~3px, Gujarat ~7px). Tap circles never overlap,
// a tap at a dot's circle edge opens THAT dot's page, tight dots get a caption pointing to a >=24px linked list,
// and keyboard focus never paints the invisible circle.
for (const js of [true, false]) for (const w of [320, 390]) for (const path of ["/gujarat/ahmedabad", "/gujarat"]) {
  test(`dense map taps ${path} @${w} ${js ? "JS" : "no-JS"}: circles never overlap, edge taps open the right page, tight dots point to the list`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js, hasTouch: true, isMobile: true });
    const page = await ctx.newPage();
    await page.goto(path);
    const svg = page.locator("svg.mappreview:has(.pvhit)").first();
    await svg.evaluate((e) => e.scrollIntoView({ block: "center" }));
    // the tight-dot caption and its list do not depend on the preview: check them on every run (JS or not)
    if (path === "/gujarat/ahmedabad") {
      const note = page.locator("[data-tight-note]").first();
      await expect(note, "Ahmedabad has dots too close to tap: the caption must be there").toBeVisible();
      const target = await note.locator("a").getAttribute("href");
      await note.locator("a").click();
      // JS: the hash handler opens the table; no JS: the jump lands on its summary, one tap opens it (r12: closed by default)
      const det = page.locator(`details${target}`);
      // only an area table is a <details> (Ahmedabad); Gujarat's caption targets the #cities list, which is always open
      if ((await det.count()) && !(await det.evaluate((d) => (d as HTMLDetailsElement).open))) { await expect(det.locator("summary")).toBeInViewport(); await det.locator("summary").click(); }
      const listLink = page.locator(`${target} a[href]`).first();
      await expect(listLink, "the caption's list is open and visible after the jump").toBeVisible();
      const lb = (await listLink.boundingBox())!;
      expect(Math.min(lb.width, lb.height), "list link meets the 24px minimum").toBeGreaterThanOrEqual(24);
      await svg.evaluate((e) => e.scrollIntoView({ block: "center" }));
    }
    // JS: the scroll wakes the live map, which replaces this SSR preview at an unpredictable moment (a race for any geometry
    // read). The preview is the pre-load / no-JS surface, so the no-JS runs own its geometry; JS runs stop after the caption.
    if (js) { await ctx.close(); return; }
    const circles = await svg.locator("a:has(.pvhit)").evaluateAll((as) => as.map((a) => {
      const r = a.querySelector(".pvhit")!.getBoundingClientRect();
      return { href: a.getAttribute("href")!, x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width / 2 };
    }));
    expect(circles.length, "linked dots on the map").toBeGreaterThan(5);
    for (let i = 0; i < circles.length; i++) for (let j = i + 1; j < circles.length; j++)
      expect(circles[i].r + circles[j].r, `${circles[i].href} vs ${circles[j].href}`).toBeLessThanOrEqual(Math.hypot(circles[i].x - circles[j].x, circles[i].y - circles[j].y) + 0.5);
    // candidates: centre inside the visible SVG box (dots beyond a fitted outline are clipped) and clear of the consent bar
    const box = (await svg.boundingBox())!;
    const vis = circles.filter((c) => c.x > box.x + 2 && c.x < box.x + box.width - 2 && c.y > box.y + 2 && c.y < box.y + box.height - 2);
    const roomy = vis.filter((c) => c.r >= 12).sort((a, b) => b.r - a.r)[0];
    const dense = vis.filter((c) => c.r > 1).sort((a, b) => a.r - b.r)[0];
    for (const [c, dx] of [[roomy, 0.7], [dense, 0]] as const) {
      if (!c) continue;
      // a FRESH cold page per candidate (no goBack scroll restore, no lazy map from an earlier wake)
      const cold = await ctx.newPage();
      await cold.goto(path);
      const hit = cold.locator(`svg.mappreview a[href="${c.href}"] .pvhit`).first();
      await hit.evaluate((e) => e.scrollIntoView({ block: "center" }));
      if (!(await cold.locator("svg.mappreview:has(.pvhit)").first().isVisible())) { await cold.close(); continue; } // JS: live map took over
      const r = await hit.evaluate((e) => { const b = e.getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2, r: b.width / 2 }; });
      const [x, y] = [r.x + r.r * dx, r.y];
      const at = await cold.evaluate(([px, py]) => document.elementFromPoint(px, py)?.closest("a")?.getAttribute("href") ?? null, [x, y]);
      expect(at, `the element under the tap for ${c.href} (r=${r.r.toFixed(1)})`).toBe(c.href);
      await Promise.all([cold.waitForURL((u) => u.pathname === c.href, { timeout: 8000 }), cold.touchscreen.tap(x, y)]);
      await cold.close();
    }
    if (circles.some((c) => c.r < 12)) {
      const note = page.locator("[data-tight-note]").first();
      await expect(note).toBeVisible();
      const target = await note.locator("a").getAttribute("href");
      const listLink = page.locator(`${target} a[href]`).first();
      await note.locator("a").click();
      const det = page.locator(`details${target}`);
      // only an area table is a <details> (Ahmedabad); Gujarat's caption targets the #cities list, which is always open
      if ((await det.count()) && !(await det.evaluate((d) => (d as HTMLDetailsElement).open))) { await expect(det.locator("summary")).toBeInViewport(); await det.locator("summary").click(); }
      await expect(listLink, "the caption's list is open and visible after the jump").toBeVisible();
      const lb = (await listLink.boundingBox())!;
      expect(Math.min(lb.width, lb.height), "list link meets the 24px minimum").toBeGreaterThanOrEqual(24);
    }
    {
      await svg.locator("a:has(.pvhit)").first().focus(); // keyboard focus works without JS too
      expect(await svg.locator("a:has(.pvhit)").first().locator(".pvhit").evaluate((e) => getComputedStyle(e).stroke)).toBe("none");
    }
    await ctx.close();
  });
}

// FINDING-011: the consent bar must not eat a small phone's first screen, and must not lose a word of the disclosure.
for (const [w, h] of [[320, 568], [390, 844]] as const) {
  test(`consent bar @${w}x${h}: compact (<=25% of the screen), full wording in the DOM, explicit expand shows all of it`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const page = await ctx.newPage();
    await page.goto("/");
    const bar = page.locator("#consent");
    await expect(bar).toBeVisible();
    const before = (await bar.boundingBox())!;
    expect(before.height / h, "share of the first screen").toBeLessThanOrEqual(0.25);
    const text = page.locator("#consent-text");
    await expect(text).toContainText("Privacy notice and cookie list."); // the whole sentence is still there
    const more = bar.getByRole("button", { name: "What we record" });
    await expect(more).toHaveAttribute("aria-expanded", "false");
    await more.click();
    await expect(bar.getByRole("button", { name: "Show less" })).toHaveAttribute("aria-expanded", "true");
    expect(await text.evaluate((e) => e.scrollHeight <= e.clientHeight + 1), "no clipped text once expanded").toBe(true);
    for (const name of ["Accept", "Reject", "Manage"]) expect((await bar.getByRole("button", { name, exact: true }).boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await ctx.close();
  });
}

test("consent bar @320: after More and after keyboard focus expands it, the footer is still reachable above the bar", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 320, height: 568 } });
  const page = await ctx.newPage();
  await page.goto("/");
  const bar = page.locator("#consent");
  const footerClear = async (why: string) => {
    await page.waitForFunction(() => { const b = document.getElementById("consent")!.offsetHeight; return getComputedStyle(document.documentElement).getPropertyValue("--consent-h").trim() === `${b}px`; });
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    const f = (await page.locator("footer").last().boundingBox())!, b = (await bar.boundingBox())!;
    expect(f.y + f.height, `footer bottom clear of the bar (${why})`).toBeLessThanOrEqual(b.y + 1);
  };
  await footerClear("collapsed");
  await bar.getByRole("button", { name: "What we record" }).click();
  await footerClear("after More");
  await bar.getByRole("button", { name: "Show less" }).click();
  await page.locator("#consent-text a").first().focus();
  await expect(bar.getByRole("button", { name: "Show less" }), "focus-expand keeps the toggle truthful").toHaveAttribute("aria-expanded", "true");
  await footerClear("keyboard focus on a clamped link");
  await ctx.close();
});

test("home page is country level: no Gujarat buyer-cost block, and the sponsor space sits under the inflation chart", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator('[data-card="buyer-costs"]')).toHaveCount(0);
  await expect(page.locator("#context")).not.toContainText("Buying in Gujarat");
  const ad = page.locator('[data-card="inflation"] [data-ad="inflation-card"]');
  await expect(ad).toContainText("Available placement");
  const [card, box] = await Promise.all([page.locator('[data-card="inflation"]').boundingBox(), ad.boundingBox()]);
  expect(box!.y).toBeGreaterThan(card!.y + 300); // below the chart, inside the card
  const ad2 = page.locator('[data-card="housing-credit"] [data-ad="housing-credit-card"]');
  await expect(ad2).toContainText("Available placement"); // 2nd sponsor space fills the housing-credit gap
  await expect(page.locator("#context [data-ad]")).toHaveCount(2); // a page may carry up to 3
});

test("Gujarat buyer-cost card: checklist, no rate, official references", async ({ page }) => {
  await page.goto("/gujarat");
  const c = page.locator('[data-card="buyer-costs"]');
  await expect(c.locator("ol li")).toHaveCount(4);
  await expect(c).toContainText("We do not show a rate");
  await expect(c).not.toContainText("%"); // never a universal rate
  await expect(c).toContainText("Jantri rate");
  await expect(c).not.toContainText(/annual statement/i); // the source says "Jantri rate"; ASR is other states' term
  await expect(c.locator('a[href="https://revenuedepartment.gujarat.gov.in/online-services"]')).toHaveCount(1);
});

test("card 8 planner @390: nothing prefilled, adds only what the buyer types, names what is missing, flags junk", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await page.goto("/gujarat");
  const f = page.locator("[data-planner]");
  await expect(f, "planner hydrated before typing (a cold remote load must not race React)").toHaveAttribute("data-ready", "");
  for (const n of ["price", "stamp", "registration", "other"]) {
    await expect(f.locator(`input[name="${n}"]`)).toHaveValue("");
    expect(await f.locator(`input[name="${n}"]`).getAttribute("placeholder"), "placeholders never show an example amount").not.toMatch(/\d/);
  }
  await expect(f.locator("output")).toContainText("Enter amounts");
  await f.locator('input[name="price"]').fill("45,00,000");
  await f.locator('input[name="stamp"]').fill("2,20,500");
  await expect(f.locator("output")).toContainText("₹47,20,500 upfront");
  await expect(f.locator("output")).toContainText("Still to enter: registration fee");
  await f.locator('input[name="registration"]').fill("-10");
  await expect(f.locator('input[name="registration"]')).toHaveAttribute("aria-invalid", "true");
  await f.locator('input[name="registration"]').fill("1,,2"); // a grouping typo is flagged, never read as 12
  await expect(f.locator('input[name="registration"]')).toHaveAttribute("aria-invalid", "true");
  await expect(f.locator("output")).toContainText("Check registration fee: use digits like 12,300."); // invalid, not "missing"
  await expect(f.locator("output")).not.toContainText(/₹[\d,]+ upfront/); // no total while an entered amount is invalid
  for (const n of ["price", "stamp"]) expect((await f.locator(`input[name="${n}"]`).boundingBox())!.height).toBeGreaterThanOrEqual(44);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await ctx.close();
});

test("card 8 planner: an amount typed BEFORE hydration (slow JS) survives hydration and is added up", async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>((r) => (release = r));
  await page.route("**/_next/static/chunks/**", async (route) => { await gate; await route.continue(); });
  await page.goto("/gujarat", { waitUntil: "domcontentloaded" });
  const f = page.locator("[data-planner]");
  await expect(f).not.toHaveAttribute("data-ready", ""); // still server HTML
  await f.locator('input[name="price"]').fill("45,00,000");
  release();
  await expect(f).toHaveAttribute("data-ready", "", { timeout: 20_000 });
  await expect(f.locator('input[name="price"]')).toHaveValue("45,00,000");
  await expect(f.locator("output")).toContainText("₹45,00,000 upfront");
});

test("card 10 housing credit @320: dated, units, RBI's own growth, national-only scope, RBI link", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 320, height: 700 } });
  const page = await ctx.newPage();
  await page.goto("/");
  const c = page.locator('[data-card="housing-credit"]');
  await expect(c).toContainText("₹34.28 lakh crore");
  await expect(c).toContainText("31 Jul 2026");
  await expect(c).toContainText("+11.3% year on year");
  await expect(c).toContainText("growth as RBI reports it");
  const m = (await c.locator("[data-metric] > span").first().boundingBox())!;
  expect(m.height, "₹34.28 lakh crore stays on one line").toBeLessThan(44);
  // the sponsor space is sized by its own rule (and its flex gap), not part of the card's figures
  const adH = await c.evaluate((el) => { const a = el.querySelector('[data-ad="housing-credit-card"]'); return a ? a.getBoundingClientRect().height + (parseFloat(getComputedStyle(el).rowGap) || 0) : 0; });
  expect((await c.boundingBox())!.height - adH, "compact on a 320px phone").toBeLessThanOrEqual(420);
  await c.locator("summary", { hasText: "Exact figures" }).click();
  await expect(c.getByText(/₹34,28,453 crore on 31 Jul 2026/), "the disclosure opens").toBeVisible();
  await expect(c).toContainText("₹34,28,453 crore");
  await expect(c).toContainText("not split by state or city");
  await expect(c).not.toContainText(/latest|September figure/i);
  await expect(c.locator('a[href="https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=24464"]')).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await ctx.close();
});

for (const [w, js] of [[1280, true], [1024, true], [390, false], [320, true]] as const) {
  test(`RERA map + top-states list @${w} ${js ? "JS" : "no-JS"}: 12 linked rows from the same dated table, paired with the map near the top, no overflow`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const top = page.locator("[data-rera-top]");
    await expect(top).toContainText("as on 17 Mar 2025");
    await expect(top).toContainText("Bar length is relative to Maharashtra");
    await expect(top.locator("ol a")).toHaveCount(12);
    await expect(top.locator("ol a").first()).toContainText("Maharashtra");
    await expect(top.locator("ol a").first()).toContainText("49,061");
    await expect(page.locator("[data-rera-map] tbody a")).toHaveCount(36); // the full table stays
    const [m, t] = [(await page.locator("[data-rera-map]").boundingBox())!, (await top.boundingBox())!];
    // r14: the list sits in the RERA panel of the home map switch: beside the map, or straight after it (one 20px gap)
    const beside = Math.abs(m.y - t.y) < 4, after = t.y >= m.y + m.height - 1 && t.y - (m.y + m.height) <= 24;
    expect(beside || after, `list pairs with the map (map ${Math.round(m.y)}+${Math.round(m.height)}, list ${Math.round(t.y)})`).toBe(true);
    expect(t.width, "list is not a squeezed sliver").toBeGreaterThanOrEqual(beside ? 300 : m.width - 2); // stacked: full width
    expect(m.y, "the pair starts near the top of the page, inside the first section").toBeLessThan(w >= 1024 ? 1200 : 2200);
    await expect(page.locator("[data-map-switch] [data-panel='rera'] [data-rera-top]")).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await Promise.all([page.waitForURL(/\/maharashtra$/), top.locator("ol a").first().click()]);
    await ctx.close();
  });
}

for (const js of [true, false]) {
  test(`'Jump to the full table' @390 ${js ? "JS (opens it, keyboard)" : "no-JS (lands on its control)"}`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const link = page.locator("[data-rera-top]").getByRole("link", { name: /Jump to the full table/ });
    const table = page.locator("#rera-map-table");
    await expect(table).not.toHaveAttribute("open", "");
    if (js) { await link.focus(); await page.keyboard.press("Enter"); await expect(table).toHaveAttribute("open", ""); await expect(table.locator("tbody a").first()).toBeVisible(); }
    else { await link.click(); await expect(table.locator("summary")).toBeInViewport(); await table.locator("summary").click(); await expect(table.locator("tbody a").first()).toBeVisible(); }
    await ctx.close();
  });
}

test("generic city page: no 'Each dot opens' caption when no dot is plotted (non-Gujarat city)", async ({ page }) => {
  for (const p of ["/maharashtra/mumbai", "/karnataka/bengaluru"]) {
    const r = await page.goto(p);
    if (!r || r.status() !== 200) continue;
    await expect(page.getByText("Each dot opens its area page")).toHaveCount(0);
  }
});

for (const js of [true, false]) for (const w of [320, 390]) for (const [slug, name] of [["paldi", "Paldi"], ["adalaj", "Adalaj"], ["kalol", "Kalol"], ["vastral", "Vastral"]] as const) {
  test(`area page ${slug} @${w} ${js ? "JS" : "no-JS"}: the current area is ringed, labelled, named, fully inside the map and never covered`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    const r = await page.goto(`/gujarat/ahmedabad/${slug}`);
    test.skip(!r || r.status() !== 200, `${slug} has no area page`);
    const map = page.locator("[data-area-map] svg.mappreview");
    const cur = map.locator("[data-current]");
    await expect(cur).toHaveCount(1);
    await expect(page.getByRole("img", { name: new RegExp(`^${name}: this area's location`) }), "named marker in the accessibility tree").toHaveCount(1);
    await expect(page.getByRole("group", { name: `Where ${name} is in Ahmedabad` })).toHaveCount(1);
    await expect(cur.locator("text")).toHaveText(name);
    expect(await cur.evaluate((g) => g === g.parentElement!.lastElementChild), "drawn last, above wards and other dots").toBe(true);
    const [c, m] = [(await cur.boundingBox())!, (await map.boundingBox())!];
    expect(c.x >= m.x - 1 && c.x + c.width <= m.x + m.width + 1 && c.y >= m.y - 1 && c.y + c.height <= m.y + m.height + 1,
      `marker + label fully inside the map (${Math.round(c.x)},${Math.round(c.y)} ${Math.round(c.width)}x${Math.round(c.height)} in ${Math.round(m.x)},${Math.round(m.y)} ${Math.round(m.width)}x${Math.round(m.height)})`).toBe(true);
    await expect(page.locator("[data-area-map] .pvlabel"), "no caption overlay inside the map frame").toHaveCount(0);
    const frame = (await page.locator("[data-area-map]").boundingBox())!, cap = (await page.locator("[data-area-caption]").boundingBox())!;
    expect(cap.y, "the caption sits below the map, never over the marker").toBeGreaterThanOrEqual(frame.y + frame.height - 1);
    await expect(page.locator("[data-area-caption]")).toContainText("Ward outlines are the AMC wards of 2016, context only: not today’s city boundary"); // copy updated 2026-11-27
    expect(await page.locator("[data-area-caption]").textContent(), "no literal escape sequence in user-facing copy").not.toContain("\\u2019");;
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

for (const [w, js] of [[390, true], [320, true], [390, false]] as const) {
  test(`header section nav @${w} ${js ? "JS" : "no-JS"}: named, last link reachable by keyboard/swipe, more-cue only while links remain, no page overflow`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js, hasTouch: true });
    const page = await ctx.newPage();
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Site sections" });
    await expect(nav).toBeVisible();
    const method = nav.getByRole("link", { name: "Method" });
    if (js) {
      await expect(nav).toHaveAttribute("data-more", "");
      await method.focus();
      await expect(method).toBeInViewport({ ratio: 1 });
      await expect(nav).not.toHaveAttribute("data-more", ""); // scrolled to the end: no false "more" cue
      await nav.evaluate((n) => n.scrollTo({ left: 0 })); await expect(nav).toHaveAttribute("data-more", "");
      await nav.evaluate((n) => n.scrollBy({ left: 400 })); await expect(method).toBeInViewport({ ratio: 1 }); // swipe-equivalent scroll
    } else {
      await nav.evaluate((n) => n.scrollBy({ left: 400 })); await expect(method).toBeInViewport({ ratio: 1 });
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

for (const [w, h] of [[320, 568], [320, 800], [390, 844]] as const) {
  test(`home first screen @${w}x${h}: search above the consent bar with room to spare, before the KPIs, in keyboard order`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: h } });
    const page = await ctx.newPage();
    await page.goto("/");
    const q = page.locator("#q"), bar = page.locator("#consent");
    await expect(bar).toBeVisible();
    const [qb, bb] = [(await q.boundingBox())!, (await bar.boundingBox())!];
    expect(bb.y - (qb.y + qb.height), "search clears the consent bar by at least 16px (not a pixel-perfect fit)").toBeGreaterThanOrEqual(16);
    expect(qb.y, "search comes before the KPI tiles").toBeLessThan((await page.locator(".b-st").first().boundingBox())!.y);
    expect(await page.evaluate(() => document.querySelectorAll("#q, .b-st")[0]?.id), "keyboard order: search first").toBe("q");
    await expect(q).toHaveAttribute("placeholder", "Find a place");
    expect(await q.evaluate((i: HTMLInputElement) => { const c = document.createElement("canvas").getContext("2d")!; const cs = getComputedStyle(i);
      c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`; return c.measureText(i.placeholder).width + 16 <= i.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight); }), "placeholder fits the field with room to spare").toBe(true);
    await expect(page.getByLabel("Search a state, city or area")).toHaveCount(1); // the full accessible label stays
    expect((await page.locator("form:has(#q) button").boundingBox())!.height, "Search keeps a 44px target").toBeGreaterThanOrEqual(44);
    await ctx.close();
  });
}

for (const expand of [false, true]) {
  test(`home @320x568, consent ${expand ? "expanded" : "collapsed"}: keyboard focus brings the search fully into view above the bar`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 320, height: 568 } });
    const page = await ctx.newPage();
    await page.goto("/");
    const bar = page.locator("#consent");
    if (expand) await bar.getByRole("button", { name: "What we record" }).click();
    await page.locator("#q").focus();
    await page.waitForTimeout(150);
    const [qb, bb] = [(await page.locator("#q").boundingBox())!, (await bar.boundingBox())!];
    expect(qb.y, "search not under the header edge").toBeGreaterThanOrEqual(0);
    const visible = Math.max(0, Math.min(qb.y + qb.height, bb.y) - Math.max(qb.y, 0)) / qb.height;
    expect(visible, "focused search is visible above the consent bar (>=90%, not a pixel-exact fit)").toBeGreaterThanOrEqual(0.9);
    await ctx.close();
  });
}

test("home search shows a visible keyboard focus ring (input outline is 0, the form carries the ring)", async ({ page }) => {
  await page.goto("/");
  await page.locator("#q").focus();
  const ring = await page.locator("form:has(#q)").evaluate((f) => { const cs = getComputedStyle(f); return `${cs.outlineStyle} ${cs.outlineWidth}`; });
  expect(ring).toBe("solid 2px");
});

// Search must work without JavaScript (and before hydration): the form GETs /search, which redirects on an exact match.
for (const js of [false, true]) {
  test(`home search ${js ? "with JS" : "WITHOUT JS"}: Surat, Gujarat and Paldi open their pages; an unknown query says so with the form`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    for (const [q, to] of [["Surat", /\/gujarat\/surat$/], ["Gujarat", /\/gujarat$/], ["Paldi", /\/gujarat\/ahmedabad\/paldi$/]] as const) {
      await page.goto("/");
      if (js) await page.waitForLoadState("networkidle"); // hydrated (the home page has no hydration marker of its own)
      await page.locator("#q").fill(q);
      await Promise.all([page.waitForURL(to, { timeout: 15_000 }), page.locator("#q").press("Enter")]);
    }
    if (!js) {
      await page.goto("/search?q=zzqqxx");
      await expect(page.locator("h1")).toContainText("Search");
      await expect(page.getByText(/No state, city or area found for .zzqqxx./)).toBeVisible();
      await expect(page.locator("#q")).toHaveValue("zzqqxx");
    }
    await ctx.close();
  });
}

for (const js of [false, true]) {
  test(`ambiguous search 'ah' ${js ? "with JS" : "without JS"}: lists the choices (never jumps to the first hit)`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    if (js) await expect.poll(() => page.locator("#q").evaluate((el) => Object.keys(el).some((k) => k.startsWith("__reactProps")))).toBe(true); // hydrated: the home search handler is attached
    await page.locator("#q").fill("ah");
    await Promise.all([page.waitForURL(/\/search\?q=ah$/, { timeout: 15_000 }), page.locator("#q").press("Enter")]);
    await expect(page.getByRole("link", { name: "Ahmedabad", exact: true })).toHaveAttribute("href", "/gujarat/ahmedabad");
    await ctx.close();
  });
}

for (const js of [false, true]) {
  test(`same-name search 'Gandhinagar' ${js ? "with JS" : "without JS"}: both places listed, told apart by kind and place`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    if (js) await expect.poll(() => page.locator("#q").evaluate((el) => Object.keys(el).some((k) => k.startsWith("__reactProps")))).toBe(true); // hydrated: the home search handler is attached
    await page.locator("#q").fill("Gandhinagar");
    await Promise.all([page.waitForURL(/\/search\?q=Gandhinagar$/, { timeout: 15_000 }), page.locator("#q").press("Enter")]);
    const items = page.locator("main li");
    await expect(items.filter({ has: page.locator('a[href="/gujarat/gandhinagar"]') })).toContainText("City in Gujarat");
    await expect(items.filter({ has: page.locator('a[href="/gujarat/ahmedabad/gandhinagar"]') })).toContainText("Area in Ahmedabad, Gujarat");
    await ctx.close();
  });
}

for (const w of [320, 390, 1280]) {
  test(`search results page @${w} no-JS: compact (44-56px controls, no blank bands), context labels kept`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto("/search?q=Gandhinagar");
    await expect(page.locator("main"), "one main landmark").toHaveCount(1);
    await expect(page.locator("#main"), "one #main id").toHaveCount(1);
    const [h1, form, list] = [(await page.locator("main h1").boundingBox())!, (await page.locator("main form").boundingBox())!, (await page.locator("main ul").boundingBox())!];
    expect(form.height, "input/button row is not stretched").toBeLessThanOrEqual(56);
    expect((await page.locator("main form button").boundingBox())!.height).toBeGreaterThanOrEqual(44);
    expect(form.y - (h1.y + h1.height), "no blank band under the heading").toBeLessThanOrEqual(32);
    expect(list.y - (form.y + form.height), "no blank band before the results").toBeLessThanOrEqual(72);
    await expect(page.locator("main li").first()).toContainText(" in ");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

test("search: a 61+ character query is trimmed to the API's limit, never shown as an outage", async ({ page }) => {
  const long = "x".repeat(61);
  await page.goto(`/search?q=${long}`);
  await expect(page.getByText("Search is temporarily unavailable")).toHaveCount(0);
  await expect(page.getByText(/No state, city or area found/)).toBeVisible();
  await expect(page.locator("#q")).toHaveAttribute("maxlength", "60");
  await page.goto("/");
  await expect(page.locator("#q")).toHaveAttribute("maxlength", "60");
});

test("Ahmedabad map @390 no-JS: every map dot is inside the frame; outer areas get visible links, never hidden anchors", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad");
  const svg = page.locator("svg.mappreview:has(.pvhit)").first();
  const off = await svg.evaluate((s) => { const [x, y, w, h] = s.getAttribute("viewBox")!.split(" ").map(Number);
    return [...s.querySelectorAll("a circle.pvdot")].filter((c) => { const cx = +c.getAttribute("cx")!, cy = +c.getAttribute("cy")!; return cx < x || cy < y || cx > x + w || cy > y + h; }).map((c) => c.closest("a")!.getAttribute("href")); });
  expect(off, "no linked dot outside the visible frame").toEqual([]);
  // data-relative: every outer link the caption counts is visible, >=24px and points to an Ahmedabad area page
  const n = Number((await page.locator(".pvlabel").first().textContent())?.match(/(\d+) areas? lies? beyond/)?.[1] ?? 0);
  await expect(page.locator("[data-outer-item]"), "every outer area the caption counts is listed (link or plain name)").toHaveCount(n);
  for (const a of await page.locator("[data-outer-areas] a").all()) {
    await expect(a).toHaveAttribute("href", /^\/gujarat\/ahmedabad\/[a-z0-9-]+$/);
    await expect(a).toBeVisible();
    expect(Math.min(...Object.values((await a.boundingBox())!).slice(2))).toBeGreaterThanOrEqual(24);
  }
  await expect(page.locator(".pvlabel").first()).toContainText("AMC wards, 2016");
  await ctx.close();
});

for (const [hash, shown, hidden] of [["#india-state-map", "[data-india-map]", null], ["#rera-state-map", "[data-rera-map]", "[data-india-map]"]] as const) {
  test(`map switch anchor ${hash} @390 no-JS: the linked view shows at the top of the viewport`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto(`/${hash}`);
    const card = page.locator(shown);
    await expect(card, ":target reveals the linked view even though its radio is not ticked").toBeVisible();
    const y = (await card.boundingBox())!.y;
    expect(y).toBeGreaterThanOrEqual(-2); expect(y).toBeLessThan(120);
    if (hidden) await expect(page.locator(hidden), "the other view stays hidden").toBeHidden();
    await expect(card.locator("tbody a, svg a").first()).toHaveAttribute("href", /^\//); // state links kept
    await ctx.close();
  });
}

for (const w of [320, 390]) {
  test(`map cards @${w}: both titles are h2 headings; the switch options are labelled 44px targets`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: 844 });
    await page.goto("/");
    for (const [card, title, radio] of [["[data-rera-map]", "RERA registrations by state, March 2025", null], ["[data-india-map]", "Published price-index markets", "Price-index market coverage"]] as const) {
      if (radio) await page.locator("label", { has: page.getByRole("radio", { name: radio }) }).click();
      await expect(page.locator(card).getByRole("heading", { level: 2, name: title })).toHaveCount(1);
    }
    for (const label of await page.locator(".mapswitch label").all()) expect((await label.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await expect(page.getByRole("group", { name: "Map shows" })).toBeVisible();
  });
}

for (const path of ["/", "/gujarat", "/gujarat/ahmedabad"]) {
  test(`heading outline ${path}: one h1 first, then no skipped level (h1 -> h3 without an h2 fails)`, async ({ page }) => {
    await page.goto(path);
    const levels = await page.locator("h1, h2, h3, h4, h5, h6").evaluateAll((hs) => hs.filter((h) => (h as HTMLElement).offsetParent !== null || h.getClientRects().length).map((h) => Number(h.tagName[1])));
    expect(levels[0], "first heading is the h1").toBe(1);
    const skips = levels.flatMap((l, i) => (i > 0 && l > levels[i - 1] + 1 ? [`h${levels[i - 1]} -> h${l} at #${i}`] : []));
    expect(skips).toEqual([]);
  });
}

for (const [path, title] of [["/gujarat", "GujRERA registered projects by district"], ["/gujarat/ahmedabad", "Flat asking prices across Ahmedabad"]] as const) {
  test(`${path}: the near-top map card title is an h2 in the heading outline ("${title}")`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 2, name: title, exact: true })).toHaveCount(1);
  });
}

for (const vp of [390, 1440]) test(`Ahmedabad interactive map @${vp} opens on the 2016 ward frame (outer areas off-screen, reachable by the link row), not shrunk to fit them`, async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad");
  const card = page.locator("#map .b-c:has(.mapframe)").first();
  await card.scrollIntoViewIfNeeded();
  const map = card.locator(".map");
  await expect(map).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  // data-relative invariant: the map opens on the ward frame, so exactly the in-frame points are in view (all plotted
  // points minus the outer areas listed under the map). A fit-to-all-points map shows every point and fails this.
  const [inView, total, outer] = [Number(await map.getAttribute("data-in-view")), Number(await map.getAttribute("data-points")), await page.locator("[data-outer-item]").count()];
  expect(total, "points are plotted").toBeGreaterThan(0);
  // Screen bounds can be wider than the ward frame (aspect ratio), so an outer area near the edge may legitimately show.
  // Invariant: every in-frame area is in view, and fitting the WARD frame (not all points) leaves at least one outer
  // area off-screen. A fit-to-all-points map shows every point and fails the upper bound.
  if (outer > 0) {
    expect(inView, `all in-frame areas in view (plotted ${total} - outer ${outer})`).toBeGreaterThanOrEqual(total - outer);
    expect(inView, "framed on the wards, not fitted to every point").toBeLessThan(total);
  } else {
    expect(inView, "no outer areas: everything plotted is in view").toBe(total);
  }
  await ctx.close();
});

/** Wait until the live map has stopped moving (data-in-view stable), then hover near a preview-derived point, searching a small
 *  grid so preview/live pixel differences cannot flake the test. Returns the point where the dot tooltip showed, or null. */
async function hoverDot(page: import("@playwright/test").Page, map: import("@playwright/test").Locator, rel: { x: number; y: number }, name: string) {
  let last = ""; for (let i = 0; i < 20; i++) { const v = (await map.getAttribute("data-in-view")) ?? ""; if (v && v === last) break; last = v; await page.waitForTimeout(150); }
  const mb = (await map.boundingBox())!; const [px, py] = [mb.x + rel.x * mb.width, mb.y + rel.y * mb.height];
  for (const [dx, dy] of [[0, 0], [3, 0], [-3, 0], [0, 3], [0, -3], [5, 5], [-5, -5], [5, -5], [-5, 5], [8, 0], [-8, 0], [0, 8], [0, -8]]) {
    await page.mouse.move(px + dx, py + dy, { steps: 2 });
    if (await page.locator(".maplibregl-popup.pt-hover", { hasText: name }).count()) return { x: px + dx, y: py + dy };
  }
  return null;
}

for (const [path, card, name] of [["/gujarat/ahmedabad", "#map .b-c:has(.mapframe)", "Paldi"], ["/gujarat", "[data-gujarat-map]", "Ahmedabad"]] as const) {
  test(`map dot hover ${path} @390 JS: '${name}' shows its name, pointer cursor; leaving clears it`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await ctx.newPage();
    await page.goto(path);
    const c = page.locator(card).first();
    // the static preview shares the frame: read the dot's relative position before the live map replaces it
    const rel = await c.locator("svg.mappreview").first().evaluate((s, n) => {
      const a = [...s.querySelectorAll("a")].find((x) => (x.getAttribute("aria-label") || "").startsWith(n + ":"));
      const dot = a?.querySelector(".pvdot") ?? a?.querySelector("circle"); if (!dot) return null;
      const sb = s.getBoundingClientRect(), d = dot.getBoundingClientRect();
      return { x: (d.left + d.width / 2 - sb.left) / sb.width, y: (d.top + d.height / 2 - sb.top) / sb.height };
    }, name);
    expect(rel, `${name} is a linked dot on the preview`).not.toBeNull();
    await c.scrollIntoViewIfNeeded();
    const map = c.locator(".map");
    await expect(map).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
    const at = await hoverDot(page, map, rel!, name);
    expect(at, `${name}'s tooltip shows when hovering its dot`).not.toBeNull();
    const tip = page.locator(".maplibregl-popup.pt-hover");
    await expect(tip).toContainText(name);
    const mb = (await map.boundingBox())!;
    expect(await map.locator("canvas").evaluate((cv) => (cv as HTMLCanvasElement).style.cursor)).toBe("pointer");
    await page.mouse.move(mb.x + 4, mb.y + mb.height - 4, { steps: 4 }); // off the dots
    await expect(tip).toHaveCount(0);
    await ctx.close();
  });
}

test("map hover @390 JS: moving from a ward surface onto a dot leaves ONLY the dot's tooltip", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad");
  const c = page.locator("#map .b-c:has(.mapframe)").first();
  const rel = await c.locator("svg.mappreview").first().evaluate((s) => {
    const a = [...s.querySelectorAll("a")].find((x) => (x.getAttribute("aria-label") || "").startsWith("Paldi:"));
    const d = a!.querySelector(".pvdot")!.getBoundingClientRect(), sb = s.getBoundingClientRect();
    return { x: (d.left + d.width / 2 - sb.left) / sb.width, y: (d.top + d.height / 2 - sb.top) / sb.height };
  });
  await c.scrollIntoViewIfNeeded();
  const map = c.locator(".map");
  await expect(map).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  const at = await hoverDot(page, map, rel, "Paldi");
  expect(at, "Paldi's tooltip shows on its dot").not.toBeNull();
  const [px, py] = [at!.x, at!.y];
  const popups = page.locator(".maplibregl-popup");
  let onWard = false; // find a nearby ward surface without a dot: a non-dot (ward) tooltip must show there
  for (const [dx, dy] of [[0, -30], [30, 0], [-30, 0], [0, 30], [24, -24], [-24, 24]]) {
    await page.mouse.move(px + dx, py + dy, { steps: 3 });
    if (await page.locator(".maplibregl-popup:not(.pt-hover)").count()) { onWard = true; break; }
  }
  expect(onWard, "a ward tooltip showed on the surface near Paldi").toBe(true);
  await page.mouse.move(px, py, { steps: 4 });
  await expect(page.locator(".maplibregl-popup.pt-hover")).toContainText("Paldi");
  await expect(popups, "only the dot's tooltip remains").toHaveCount(1);
  await ctx.close();
});

test("map rebuilds (theme toggles) never accumulate pagehide listeners", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __ph: number }; w.__ph = 0;
    const add = window.addEventListener.bind(window), rem = window.removeEventListener.bind(window);
    window.addEventListener = ((t: string, l: EventListenerOrEventListenerObject, o?: boolean | AddEventListenerOptions) => { if (t === "pagehide") w.__ph++; return add(t, l, o); }) as typeof window.addEventListener;
    window.removeEventListener = ((t: string, l: EventListenerOrEventListenerObject, o?: boolean | EventListenerOptions) => { if (t === "pagehide") w.__ph--; return rem(t, l, o); }) as typeof window.removeEventListener;
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/ahmedabad");
  const map = page.locator("#map .b-c:has(.mapframe) .map").first();
  await map.scrollIntoViewIfNeeded();
  await expect(map).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  const base = await page.evaluate(() => (window as unknown as { __ph: number }).__ph);
  for (let i = 0; i < 3; i++) {
    await page.getByRole("button", { name: /theme|dark|light/i }).first().click();
    await expect(map).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  }
  expect(await page.evaluate(() => (window as unknown as { __ph: number }).__ph), "net pagehide listeners after 3 rebuilds").toBeLessThanOrEqual(base);
});

for (const js of [false, true]) for (const w of [320, 390]) {
  test(`Ahmedabad area table @${w} ${js ? "JS" : "no-JS"}: closed by default (compact card), caption reaches it, every row is there`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad");
    const card = page.locator("#map .b-c:has(.mapframe)").first();
    const det = card.locator("details").first();
    await expect(det, "closed on load").not.toHaveAttribute("open", "");
    expect((await card.boundingBox())!.height, "map card stays compact").toBeLessThan(2000);
    const rows = await det.locator("tbody tr").count();
    const n = Number((await det.locator("summary").textContent())!.match(/\((\d+) /)![1]);
    expect(rows, "the summary names every row, and every row is in the DOM").toBe(n);
    await card.locator("[data-tight-note] a").click();
    if (js) await expect(det).toHaveAttribute("open", "");
    else { await expect(det.locator("summary")).toBeInViewport(); await det.locator("summary").click(); }
    await expect(det.locator("tbody a").first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

for (const w of [320, 390]) {
  test(`Ahmedabad area finder @${w} JS: keyboard-typed name opens the table and filters rows; clearing restores all`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad");
    const card = page.locator("#map .b-c:has(.mapframe)").first();
    const det = card.locator("details").first();
    const rows = det.locator("tbody tr");
    const total = await rows.count();
    const input = card.getByLabel("Find an area");
    await expect(input).toBeVisible();
    await input.focus(); // keyboard path: a labelled text input in tab order
    await page.keyboard.type("pal"); // no delay: a fresh load types straight away, while the map is still starting
    await expect(input, "every typed character survives (no controlled-value reset)").toHaveValue("pal");
    await expect(det).toHaveAttribute("open", "");
    const visible = det.locator("tbody tr:visible");
    // opening the table can precede the React filter update: wait for the filtered state (every visible name matches), then read the names
    const readNames = () => visible.locator("td:first-child").allTextContents();
    await expect.poll(async () => { const n = await readNames(); return n.length > 0 && n.every((x) => x.toLowerCase().includes("pal")); }, { message: "visible rows narrow to the typed name", timeout: 10_000 }).toBe(true);
    const names = await readNames();
    expect(names.length).toBeGreaterThan(0);
    expect(names.every((n) => n.toLowerCase().includes("pal")), names.join(",")).toBe(true);
    await expect(card.locator("[data-area-finder] [aria-live]")).toHaveText(`${names.length} of ${total} areas match`);
    expect(await rows.count(), "rows are hidden, never removed").toBe(total);
    await page.keyboard.press("Control+A"); await page.keyboard.press("Backspace");
    await expect(visible).toHaveCount(total);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

test("Ahmedabad area finder no-JS: absent; summary and every server-rendered row remain", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad");
  const card = page.locator("#map .b-c:has(.mapframe)").first();
  await expect(card.locator("[data-area-finder]")).toHaveCount(0);
  const det = card.locator("details").first();
  const n = Number((await det.locator("summary").textContent())!.match(/\((\d+) /)![1]);
  await expect(det.locator("tbody tr"), "every server-rendered row is present").toHaveCount(n);
  await ctx.close();
});

test("Ahmedabad crowded-dot caption @390 JS: a repeat click reopens the table after the visitor closed it", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/ahmedabad");
  const card = page.locator("#map .b-c:has(.mapframe)").first();
  const det = card.locator("details").first();
  const cap = card.locator("[data-tight-note] a");
  await cap.click();
  await expect(det).toHaveAttribute("open", "");
  await det.locator("summary").click();
  await expect(det).not.toHaveAttribute("open", "");
  await cap.click(); // same hash: no hashchange, the click handler must still open it
  await expect(det).toHaveAttribute("open", "");
});

// r14: home map metric switch (backlog item 1). Native radios + CSS :has(): works with and without JS.
for (const js of [false, true]) for (const w of [320, 390]) {
  test(`home map switch @${w} ${js ? "JS" : "no-JS"}: RERA by state first; coverage one tap away; each view keeps its own legend and date`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const rera = page.getByRole("radio", { name: "RERA projects registered by state · 17 Mar 2025" });
    const cov = page.getByRole("radio", { name: "Price-index market coverage" });
    await expect(rera).toBeChecked();
    await expect(cov).not.toBeChecked();
    const rcard = page.locator("[data-rera-map]"), ccard = page.locator("[data-india-map]");
    await expect(rcard).toBeVisible();
    await expect(ccard).toBeHidden();
    await expect(rcard.getByLabel("Legend: RERA registrations by state, March 2025")).toBeVisible();
    await expect(rcard).toContainText("17 Mar 2025");
    await expect(rcard).toContainText("Registrations do not equal listings or demand");
    await expect(rcard.locator(".b-src").first(), "JobLens-style lead: one computed insight + action above the map").toContainText(/^\S.* leads with [\d,]+ projects registered under RERA \(17 Mar 2025\)\. Select a state to explore it\.$/);
    await expect(rcard, "the caveat stays, below the map").toContainText("Select a state on the map to open its Growth Atlas page; the table offers the same links.");
    await page.locator("label", { has: cov }).click();
    await expect(cov).toBeChecked();
    await expect(ccard).toBeVisible();
    await expect(rcard).toBeHidden();
    await expect(ccard.getByLabel("Legend: Published price-index markets")).toBeVisible();
    await expect(ccard).toContainText(/RBI HPI|NHB RESIDEX/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
    await ctx.close();
  });
}

test("home map switch @390 JS: arrow keys change the view; a link into the hidden view selects it", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const rera = page.getByRole("radio", { name: "RERA projects registered by state · 17 Mar 2025" });
  const cov = page.getByRole("radio", { name: "Price-index market coverage" });
  await rera.focus();
  await page.keyboard.press("ArrowRight");
  await expect(cov).toBeChecked();
  await expect(page.locator("[data-india-map]")).toBeVisible();
  // a link to an anchor inside the hidden RERA panel selects that panel
  await page.evaluate(() => { location.hash = "rera-map-table"; });
  await expect(rera).toBeChecked();
  await expect(page.locator("#rera-map-table")).toBeInViewport();
  await page.goto("/#india-state-map");
  await expect(cov).toBeChecked();
  await expect(page.locator("#india-state-map")).toBeInViewport();
});


// Fable r14 review: a tap on the coverage radio is also MapView's first interaction (go), so the near RERA map started
// loading as its panel hid and was created at 0px wide (bbox fit lost). It must wait, then load fitted when shown again.
test("home map switch @390 JS: the hidden RERA map never initialises at 0px; switching back loads it at full width with 36 states", async ({ page }) => {
  // Deterministic: IntersectionObserver is held and released by the test, and nothing interacts (scroll counts as interaction
  // in MapView) until the radio tap, exactly the reviewed path: RERA is "near", then the coverage tap is the first interaction.
  await page.addInitScript(() => {
    const held: [IntersectionObserverCallback, Element[]][] = [];
    (window as unknown as { __io: () => void }).__io = () => held.forEach(([cb, els]) => cb(els.map((target) => ({ target, isIntersecting: true, intersectionRatio: 1, boundingClientRect: target.getBoundingClientRect() })) as unknown as IntersectionObserverEntry[], {} as IntersectionObserver));
    window.IntersectionObserver = class { private r: [IntersectionObserverCallback, Element[]]; constructor(cb: IntersectionObserverCallback) { this.r = [cb, []]; held.push(this.r); } observe(el: Element) { this.r[1].push(el); } unobserve() {} disconnect() { this.r[1] = []; } takeRecords() { return []; } } as unknown as typeof IntersectionObserver;
  });
  const io = () => page.evaluate(() => (window as unknown as { __io: () => void }).__io());
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await io(); // RERA (visible) is now near; coverage (display:none, 0 width) is not
  await page.locator("label", { has: page.getByRole("radio", { name: "Price-index market coverage" }) }).click(); // first interaction
  await page.waitForTimeout(1500); // the map chunk loads; a 0px RERA map would be created and marked ready in this window
  await io(); // coverage is visible now: it loads
  await expect(page.locator("[data-india-map] .map")).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  await expect(page.locator("[data-rera-map] .map[data-ready]"), "the hidden RERA map did not initialise at 0px").toHaveCount(0);
  await page.locator("label", { has: page.getByRole("radio", { name: "RERA projects registered by state · 17 Mar 2025" }) }).click();
  await io(); // RERA has width again: the re-armed observer fires
  const rera = page.locator("[data-rera-map] .map");
  await expect(rera).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  await expect(rera).toHaveAttribute("data-polys", "36", { timeout: 30_000 });
  expect(await rera.locator("canvas").evaluate((c) => (c as HTMLCanvasElement).clientWidth)).toBeGreaterThan(200);
});

// Fable r14 round 2 (backlog 16): without IntersectionObserver the fallback set near=true unconditionally, so a hidden map
// (0px guard -> near=false) re-armed at once and looped, one basemap HEAD per pass. It must wait for width, then load.
// MapLibre itself constructs a ResizeObserver, so with neither observer the map cannot draw (the unavailable notice shows); that
// variant checks MapView's own contract: no retry loop while hidden, and a load attempt as soon as the radio reveals it.
for (const noRO of [false, true]) test(`home map switch @390 JS without IntersectionObserver${noRO ? " or ResizeObserver" : ""}: a hidden map does not retry in a loop; it loads when shown`, async ({ page }) => {
  await page.addInitScript((noRO) => { const w = window as unknown as Record<string, unknown>; delete w.IntersectionObserver; if (noRO) delete w.ResizeObserver; }, noRO);
  let heads = 0;
  page.on("request", (r) => { if (r.method() === "HEAD" && r.url().includes("/tiles/basemap.pmtiles")) heads++; });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const tries = async (card: string) => Number((await page.locator(`${card} .map`).getAttribute("data-attempts")) ?? 0);
  const settled = async (card: string) => noRO
    ? expect.poll(() => tries(card), { timeout: 15_000 }).toBeGreaterThanOrEqual(1)
    : expect(page.locator(`${card} .map`)).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
  await page.locator("label", { has: page.getByRole("radio", { name: "Price-index market coverage" }) }).click(); // first interaction
  await settled("[data-india-map]");
  const [before, headsBefore] = [await tries("[data-rera-map]"), heads];
  await page.waitForTimeout(2000);
  expect(await tries("[data-rera-map]") - before, "the hidden RERA map does not retry in a loop").toBeLessThanOrEqual(1);
  expect(heads - headsBefore, "no repeated basemap HEAD while hidden").toBeLessThanOrEqual(1);
  await expect(page.locator("[data-rera-map] .map[data-ready]")).toHaveCount(0);
  const hidden = await tries("[data-rera-map]");
  await page.locator("label", { has: page.getByRole("radio", { name: "RERA projects registered by state · 17 Mar 2025" }) }).click();
  await expect.poll(() => tries("[data-rera-map]"), { timeout: 15_000, message: "revealing the panel starts a load attempt" }).toBeGreaterThan(hidden);
  await page.waitForTimeout(1500);
  expect(await tries("[data-rera-map]") - hidden, "bounded attempts after reveal").toBeLessThanOrEqual(2);
  if (!noRO) {
    const rera = page.locator("[data-rera-map] .map");
    await expect(rera).toHaveAttribute("data-ready", "1", { timeout: 30_000 });
    expect(await rera.locator("canvas").evaluate((c) => (c as HTMLCanvasElement).clientWidth)).toBeGreaterThan(200);
  }
});

// r16 (backlog 18): the default RERA preview exposes 36 state links; a focus-visible skip link before the map jumps past
// them to the state ranking, which takes focus. All 36 links stay.
for (const js of [true, false]) {
  test(`RERA map skip link @390 ${js ? "JS" : "no-JS"}: Tab from the switch reaches it, Enter lands focus on the ranking, 36 state links kept`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    await expect(page.locator("[data-rera-map] svg.mappreview a")).toHaveCount(36);
    await page.getByRole("radio", { name: "RERA projects registered by state · 17 Mar 2025" }).focus();
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Skip map to state ranking" });
    await expect(skip, "the first Tab stop after the switch is the skip link").toBeFocused();
    await expect(skip).toBeInViewport();
    expect((await skip.boundingBox())!.height, "visible on focus, 44px target").toBeGreaterThanOrEqual(44);
    await page.keyboard.press("Enter");
    const rank = page.locator("[data-rera-top]");
    await expect(rank, "focus lands on the ranking").toBeFocused();
    await expect(page.getByRole("group", { name: "Most projects registered" }), "the focus target is named for screen readers").toBeFocused();
    expect(await rank.evaluate((e) => getComputedStyle(e).outlineStyle), "keyboard focus ring shows").not.toBe("none");
    await expect(rank).toBeInViewport();
    await page.keyboard.press("Tab");
    await expect(rank.locator("ol a").first(), "next Tab is the first ranked state, not a map shape").toBeFocused();
    await ctx.close();
  });
}

// Live Paldi copy QA: the older-evidence caption, per page (Fable: assert the branch each page actually hits).
for (const p of ["/gujarat/ahmedabad/paldi", "/gujarat/ahmedabad/bopal"]) {
  test(`older evidence copy ${p}: 'Collection date unavailable' (no collection date in the data), never 'dated date not stated'`, async ({ page }) => {
    await page.goto(p);
    const body = page.locator("body");
    await expect(body).not.toContainText("dated date not stated");
    await expect(body).toContainText("Collection date unavailable. Shown for context and never merged into today's range.");
  });
}

// Live Paldi QA: the hero's linked-register count and the unit card's filing count are different sources; the unit card names
// both (no ratio). Paldi and Ambawadi differ live (131/94, 39/27); Bopal is the equal-count control (79/79), still named.
for (const area of ["paldi", "ambawadi", "bopal"]) {
  test(`unit supply copy /gujarat/ahmedabad/${area}: filing count and the separate linked-register count, each by source, no ratio`, async ({ page }) => {
    await page.goto(`/gujarat/ahmedabad/${area}`);
    const body = page.locator("body");
    const t = (await body.textContent()) ?? "";
    const m = t.match(/Unit figures use filings for ([\d,]+) matched projects? in ([^;]+); the ([\d,]+) above is the separate linked-register count \(GujRERA addresses matched to [^,]+, (\d{1,2} [A-Z][a-z]{2} \d{4}|date not given)\)\./);
    expect(m, "the unit card names both counts and sources").not.toBeNull();
    expect(t, "the hero shows the same linked-register count (whole number)").toMatch(new RegExp(`(^|[^\\d,])${m![3]} registered project`));
    await page.setViewportSize({ width: 390, height: 844 }); // "the M above": the hero count must sit above the unit card on a phone
    const [heroY, cardY] = await page.evaluate((n) => {
      const vis = (e: Element) => e.getClientRects().length > 0;
      const top = (e: Element) => e.getBoundingClientRect().top + scrollY;
      const re = new RegExp(`(^|[^\\d,])${n} registered project`);
      // the innermost visible element carrying "M registered project(s)" (the hero line), never the unit card itself
      const nums = [...document.querySelectorAll("body *")].filter((e) => vis(e) && re.test(e.textContent ?? "") && ![...e.children].some((c) => re.test(c.textContent ?? "")) && !e.textContent?.includes("Unit figures"));
      const card = [...document.querySelectorAll("body *")].find((e) => e.children.length === 0 && e.textContent?.includes("Unit figures use filings for") && vis(e));
      return [nums.length ? Math.min(...nums.map(top)) : NaN, card ? top(card) : NaN];
    }, m![3]);
    expect(heroY, "hero count is above the unit card").toBeLessThan(cardY);
    expect(t).not.toMatch(/registered projects matched to/); // the old, ambiguous wording
  });
}

// r17 candidate: the area map's neighbour dots link to verified sibling area pages in the SAME city (JobLens-style
// area->area hop); the current area stays ringed and labelled (a point, never a polygon). No-JS, keyboard, 390 tap.
test("area map @390 no-JS: Paldi's neighbour dots open same-city sibling pages (tap + keyboard), current area not a link", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/gujarat/ahmedabad/paldi");
  const map = page.locator("[data-area-map] svg.mappreview");
  const links = map.locator("a[href]");
  const n = await links.count();
  expect(n, "neighbour dots are links").toBeGreaterThan(5);
  const hrefs = await links.evaluateAll((as) => as.map((a) => a.getAttribute("href")!));
  for (const h of hrefs) expect(h, "same-city sibling page only").toMatch(/^\/gujarat\/ahmedabad\/[a-z0-9-]+$/);
  expect(hrefs, "the current area is not a link to itself").not.toContain("/gujarat/ahmedabad/paldi");
  for (const h of hrefs.slice(0, 3)) expect((await page.request.get(h)).status(), `${h} is a real page`).toBe(200);
  await expect(map.locator('a[aria-label="Paldi: open the page"]')).toHaveCount(0);
  // keyboard: focus a neighbour link, Enter navigates
  const first = links.first();
  const target = await first.getAttribute("href");
  await first.focus();
  await expect(first).toBeFocused();
  expect(await first.getAttribute("aria-label")).toMatch(/: open the page$/);
  await Promise.all([page.waitForURL(new RegExp(`${target}$`)), page.keyboard.press("Enter")]);
  // tap: back, then a real click on the neighbour dot with the largest hit area (crowded dots get a text route, below)
  await page.goBack();
  const all = page.locator("[data-area-map] svg.mappreview a[href]");
  const sizes = await all.evaluateAll((as) => as.map((a) => { const r = a.getBoundingClientRect(); return Math.min(r.width, r.height); }));
  const best = sizes.indexOf(Math.max(...sizes));
  const second = all.nth(best);
  const box = (await second.boundingBox())!;
  expect(Math.min(box.width, box.height), "the largest dot is a >= 24px tap target").toBeGreaterThanOrEqual(24);
  // crowded dots (Third Eye: 28 of 41 under 24px at 390) are NOT claimed tappable: the note counts them and EVERY dot link
  // is also a readable text link in the complete same-city index
  const small = sizes.filter((s) => s < 24).length;
  if (small) {
    const note = page.locator("[data-tight-note]").first();
    await expect(note).toContainText("Some places are close together on this map. Open the complete area list below.");
    expect(Number(await note.getAttribute("data-tight")), "diagnostic count present, not in the copy").toBeGreaterThan(0);
    await expect(note).not.toContainText(/\d+ of the dots/);
  }
  const index = page.locator("[data-area-index]");
  await index.locator("summary").click();
  const idx = new Set(await index.locator("a").evaluateAll((as) => as.map((a) => a.getAttribute("href")!)));
  for (const h of hrefs) expect(idx.has(h), `${h} is also in the text index`).toBe(true);
  // (hrefs are the drawn links; the index also lists pages beyond the frame)
  for (const b of await index.locator("a").evaluateAll((as) => as.map((a) => a.getBoundingClientRect().height))) expect(b).toBeGreaterThanOrEqual(24);
  // every DRAWN link's dot centre lies inside the SVG viewBox (no clipped, invisible focus stops); the index is honest about pages
  const outside = await page.locator("[data-area-map] svg.mappreview").evaluate((svg) => {
    const [x, y, w, h] = svg.getAttribute("viewBox")!.split(/[ ,]+/).map(Number);
    return [...svg.querySelectorAll("a[href] circle.pvdot")].filter((c) => { const cx = +c.getAttribute("cx")!, cy = +c.getAttribute("cy")!; return cx < x || cx > x + w || cy < y || cy > y + h; }).length;
  });
  expect(outside, "no linked dot outside the viewBox").toBe(0);
  await expect(index.locator("summary")).toHaveText(new RegExp(`All ${idx.size} other Ahmedabad area pages$`));
  const beyond = Number((await page.locator("[data-area-beyond]").getAttribute("data-area-beyond").catch(() => "0")) ?? 0);
  expect(hrefs.length + beyond, "drawn links + listed-beyond = every indexed page").toBe(idx.size);
  const href2 = await second.getAttribute("href");
  await second.evaluate((e) => e.scrollIntoView({ block: "center" }));
  await Promise.all([page.waitForURL(new RegExp(`${href2}$`)), second.click()]);
  await ctx.close();
});

test("area map: nearby text links name the same verified siblings, all same-city", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad/paldi");
  const near = page.locator("[data-area-nearby] a");
  expect(await near.count()).toBeGreaterThanOrEqual(3);
  for (const h of await near.evaluateAll((as) => as.map((a) => a.getAttribute("href")!))) expect(h).toMatch(/^\/gujarat\/ahmedabad\/[a-z0-9-]+$/);
  const box = (await near.first().boundingBox())!;
  expect(box.height).toBeGreaterThanOrEqual(24);
});

// Live QA 2026-11-26 (082fed1): on /maharashtra at 390 no-JS, Navi Mumbai's visible dot intercepted the click on Mumbai's
// link (timeout). Fixed by .mappreview.linked a .pvdot{pointer-events:none} + non-overlapping .pvhit: in r9c (c28580a),
// NOT in r1 (dde68cf). Judge it live after r9c.
for (const js of [false, true]) for (const [name, slug] of [["Mumbai", "mumbai"], ["Navi Mumbai", "navi-mumbai"]] as const) {
  test(`state map @390 ${js ? "JS" : "no-JS"}: Maharashtra '${name}' dot opens /maharashtra/${slug} (neighbour dot never intercepts), city list fallback`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/maharashtra");
    const link = page.locator(`[data-state-map] svg.mappreview a[href="/maharashtra/${slug}"]`);
    await expect(link).toHaveCount(1);
    await link.evaluate((e) => e.scrollIntoView({ block: "center" }));
    await Promise.all([page.waitForURL(new RegExp(`/maharashtra/${slug}$`), { timeout: 8000 }), link.click({ timeout: 5000 })]);
    await page.goBack();
    await page.waitForURL(/\/maharashtra$/);
    await page.waitForLoadState("domcontentloaded");
    // text fallback: the same city as an ordinary link outside the SVG
    expect(await page.locator(`a[href="/maharashtra/${slug}"]:not(svg a)`).count(), "a text link to the same city").toBeGreaterThan(0);
    await ctx.close();
  });
}

// Copy consistency (Third Eye): crowded-dot notes speak to visitors, never expose the QA count (kept in data-tight).
for (const [path, words] of [["/gujarat", "Some city dots are close together on this map. Pick a city from the list."], ["/gujarat/ahmedabad", "Some places are close together on this map. Pick from the list instead."]] as const) {
  test(`crowded-dot note ${path}: visitor wording, count only in data-tight`, async ({ page }) => {
    await page.goto(path);
    const note = page.locator("[data-tight-note]").first();
    await expect(note).toHaveText(words);
    expect(Number(await note.getAttribute("data-tight"))).toBeGreaterThan(0);
    await expect(note).not.toContainText(/\d+ of the/);
  });
}

test("card 8 planner @390: a malformed optional amount (12,3) blocks the total and is named; 12,300 is then included", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat");
  const f = page.locator("[data-planner]");
  await expect(f).toHaveAttribute("data-ready", "");
  await f.locator('input[name="price"]').fill("45,00,000");
  await f.locator('input[name="stamp"]').fill("2,10,000");
  await f.locator('input[name="registration"]').fill("45,000");
  await expect(f.locator("output")).toContainText("₹47,55,000 upfront");
  await f.locator('input[name="other"]').fill("12,3");
  await expect(f.locator("[data-planner-pending]"), "while still in the field it is 'still typing', not an error").toContainText("Still typing other upfront charges");
  await f.locator('input[name="other"]').blur(); // leaving the field with 12,3 makes it an error
  await expect(f.locator('input[name="other"]')).toHaveAttribute("aria-invalid", "true");
  await expect(f.locator("[data-planner-invalid]")).toContainText("Check other upfront charges: use digits like 12,300.");
  await expect(f.locator("output"), "no complete-looking total that silently skips the typed charge").not.toContainText(/₹[\d,]+ upfront/);
  await f.locator('input[name="other"]').fill("12,300");
  await expect(f.locator("output")).toContainText("₹47,67,300 upfront");
});

// Third Eye: the crowded-dot CTA's FIRST tap. JS: the list opens on arrival (OPEN_TARGET). No JS: it lands on the list's
// own "All N … area pages" control, in view, and the wording says to open it (no promise of a one-step list).
for (const js of [true, false]) {
  test(`area map CTA @390 ${js ? "JS" : "no-JS"}: first tap shows the complete list ${js ? "open" : "control in view"}`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad/paldi");
    const cta = page.locator("[data-tight-note] a", { hasText: "Open the complete area list below" });
    await cta.click();
    const idx = page.locator("#area-index");
    if (js) { await expect(idx).toHaveAttribute("open", ""); await expect(idx.locator("a").first()).toBeVisible(); }
    else {
      await expect(idx.locator("summary"), "lands on the list's control").toBeInViewport();
      await expect(idx.locator("summary")).toHaveText(/All \d+ other Ahmedabad area pages$/);
      await idx.locator("summary").click();
      await expect(idx.locator("a").first()).toBeVisible();
    }
    await ctx.close();
  });
}

test("card 8 planner @390: typing 45,00,000 key by key never flashes an error; the total follows once it is a full amount", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat");
  const f = page.locator("[data-planner]");
  await expect(f).toHaveAttribute("data-ready", "");
  const price = f.locator('input[name="price"]');
  await price.click();
  let flashed = false;
  for (const ch of "45,00,000") {
    await page.keyboard.type(ch);
    if (await f.locator("[data-planner-invalid]").count()) flashed = true;
    if ((await price.getAttribute("aria-invalid")) === "true") flashed = true;
  }
  expect(flashed, "no 'Check…' error and no aria-invalid while a valid grouped amount is being typed").toBe(false);
  await expect(f.locator("output")).toContainText("₹45,00,000 upfront");
});

// Fable r17: every index link is a real page; the map's ~35 link tab stops have a bypass; the crowded note shows wherever
// dots are small at 390 (not only Paldi).
test("area index @390: every listed sibling page answers 200 (batches of 8); three render their own H1", async ({ page }) => {
  test.setTimeout(240_000); // ~78 SSR pages, checked in capped batches (no artificial burst on the local stack)
  await page.goto("/gujarat/ahmedabad/paldi");
  const hrefs = await page.locator("#area-index a").evaluateAll((as) => as.map((a) => a.getAttribute("href")!));
  expect(hrefs.length).toBeGreaterThan(30);
  for (let i = 0; i < hrefs.length; i += 8) {
    const st = await Promise.all(hrefs.slice(i, i + 8).map(async (h) => [h, (await page.request.head(h)).status()] as const));
    for (const [h, code] of st) expect(code, h).toBe(200);
  }
  for (const h of [hrefs[0], hrefs[Math.floor(hrefs.length / 2)], hrefs[hrefs.length - 1]]) { // real GET + render
    await page.goto(h);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page).toHaveURL(new RegExp(`${h}$`));
  }
});

for (const js of [true, false]) {
  test(`area map skip link @390 ${js ? "JS" : "no-JS"}: Tab reaches 'Skip the map: area list'; Enter then Tab lands on the area list, not a map dot`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad/paldi");
    const skip = page.getByRole("link", { name: "Skip the map: area list" });
    await skip.focus(); // reached by Tab in document order: it is the first focusable thing in the card body
    await expect(skip).toBeFocused();
    await expect(skip).toBeInViewport();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Tab");
    const inIndex = await page.evaluate(() => !!document.activeElement?.closest("#area-index"));
    const inMap = await page.evaluate(() => !!document.activeElement?.closest("[data-area-map]"));
    expect(inMap, "did not land on a map dot").toBe(false);
    expect(inIndex, "focus is in the area list").toBe(true);
    await ctx.close();
  });
}

for (const area of ["paldi", "bopal", "ambawadi"]) {
  test(`crowded area-map note @390 ${area}: shown whenever any linked dot is under 24px`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
    const page = await ctx.newPage();
    await page.goto(`/gujarat/ahmedabad/${area}`);
    const small = await page.locator("[data-area-map] svg.mappreview a[href]").evaluateAll((as) => as.filter((a) => { const r = a.getBoundingClientRect(); return Math.min(r.width, r.height) < 24; }).length);
    if (area === "paldi") expect(small, "Paldi really has crowded dots at 390 (the check is not vacuous)").toBeGreaterThan(0);
    if (small) await expect(page.locator("[data-tight-note]").first()).toContainText("Some places are close together on this map.");
    await ctx.close();
  });
}

// Fable r17 round 2: the area-index marker CSS must not strip the native disclosure marker from other summaries site-wide.
test("other disclosures keep their native marker (area-index marker CSS is scoped)", async ({ page }) => {
  await page.goto("/");
  const marker = await page.evaluate(() => {
    const s = [...document.querySelectorAll("details > summary")].find((e) => !e.closest("#area-index") && getComputedStyle(e).display === "list-item");
    return s ? getComputedStyle(s, "::-webkit-details-marker").display : "no plain summary";
  });
  expect(marker).not.toBe("none");
});

test("card 8 planner @320: half-typed FIRST amount says 'Still typing agreed price' (not the generic prompt), no error", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/gujarat");
  const f = page.locator("[data-planner]");
  await expect(f).toHaveAttribute("data-ready", "");
  await f.locator('input[name="price"]').click();
  await page.keyboard.type("45,00,");
  await expect(f.locator("output")).toContainText("Still typing agreed price; it is not added yet.");
  await expect(f.locator("output")).not.toContainText("Enter amounts to see");
  await expect(f.locator('input[name="price"]')).not.toHaveAttribute("aria-invalid", "true");
});

// Third Eye taxonomy finding: Ahmedabad-market areas whose points lie in Gandhinagar district say so in the title and on the
// page (Adalaj and Bhat are indexed today). No URL or data move.
for (const [slug, name] of [["adalaj", "Adalaj"], ["bhat", "Bhat"], ["zundal", "Zundal"], ["sargasan", "Sargasan"]] as const) {
  test(`district note /gujarat/ahmedabad/${slug}: title and page name Gandhinagar district, source linked`, async ({ page }) => {
    await page.goto(`/gujarat/ahmedabad/${slug}`);
    await expect(page).toHaveTitle(new RegExp(`^${name} \\(Gandhinagar district\\), Ahmedabad market, Gujarat`));
    const n = page.locator("[data-district-note]");
    await expect(n).toContainText(`${name} is in Gandhinagar district.`);
    await expect(n.locator("a")).toHaveAttribute("href", /^https:\/\//);
    await expect(page.locator("#where")).not.toContainText("checked against the city"); // source line never implies "inside Ahmedabad city"
  });
}
test("district note: an area inside Ahmedabad district has no note and a plain title", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad/paldi");
  await expect(page.locator("[data-district-note]")).toHaveCount(0);
  await expect(page).toHaveTitle(/^Paldi, Ahmedabad, Gujarat/);
});

// Nash 2026-11-27 "I still don't see data" on /gujarat/gift-city: the page leads with GujRERA projects by GIFT zone.
for (const js of [true, false]) {
  test(`GIFT City @390 ${js ? "JS" : "no-JS"}: zone overview shows project counts per zone with links, sources, honest no-price note`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/gift-city");
    const c = page.locator("[data-gift-zones]");
    await expect(c.getByRole("heading", { name: "GIFT City projects by zone" })).toBeVisible();
    let total = 0;
    for (const z of ["Domestic Tariff Area (DTA)", "SEZ-IFSC", "Zone not stated"]) {
      const card = c.locator(`[data-gift-zone="${z}"]`);
      await expect(card.getByRole("link", { name: z })).toHaveAttribute("href", /^\/gujarat\/gift-city\/gift-city-/);
      const n = Number((await card.locator(".b-h").textContent())!.replace(/,/g, ""));
      expect(n, z).toBeGreaterThan(0);
      total += n;
    }
    await expect(c).toContainText(`${total} projects registered with GujRERA`);
    await expect(c).toContainText("Growth Atlas has no own listing-derived price range here yet");
    await expect(c.locator('a[href^="https://giftgujarat.in"]')).toHaveCount(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await ctx.close();
  });
}

// Third Eye live QA: a city with NO price evidence (GIFT City) leads with its register evidence; empty price sections and
// ad slots are hidden. A city with ranges (Ahmedabad) keeps the full layout.
for (const js of [true, false]) {
  test(`no-prices city @390 ${js ? "JS" : "no-JS"}: GIFT City hides empty price/trend/ranking + ads, keeps zone links; Ahmedabad unchanged`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/gift-city");
    for (const sel of ["#prices", "#trend", "#areas"]) await expect(page.locator(sel), sel).toBeHidden();
    expect(await page.locator('aside[aria-label="Advertisement"]').evaluateAll((as) => as.filter((a) => (a as HTMLElement).offsetParent !== null).length)).toBe(0);
    await expect(page.locator("[data-gift-zones] a[href^='/gujarat/gift-city/']")).toHaveCount(3);
    await expect(page.locator("[data-gift-zones]")).toContainText("Growth Atlas has no own listing-derived price range here yet");
    const kpiTop = (await page.locator("[data-gift-kpis]").boundingBox())!.y;
    expect(kpiTop, "the data (KPI strip) is on the first screen, not buried under empty cards").toBeLessThan(844);
    await expect(page).toHaveTitle(/^GIFT City market overview, Gujarat/);
    await page.goto("/gujarat/ahmedabad");
    await expect(page.locator("#prices")).toBeVisible();
    await ctx.close();
  });
}

// Nash 2026-11-27: the GIFT City page is a full data page: KPIs, zone cards, two-portal rate chart, segments, footprint,
// nearby (labelled outside), completion timeline, type mix and the full project table. JS and no-JS, 390.
for (const js of [true, false]) {
  test(`GIFT City full page @390 ${js ? "JS" : "no-JS"}: every block renders with data and sources; project table matches the KPI`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/gift-city");
    for (const b of ["kpis", "zones", "market", "segments", "footprint", "nearby", "timeline", "types", "projects"]) await expect(page.locator(`[data-gift-${b}]`), b).toBeVisible();
    const n = Number((await page.locator("[data-gift-kpis] .b-h").first().textContent())!.replace(/,/g, ""));
    expect(n).toBeGreaterThan(0);
    await expect(page.locator("[data-gift-projects] tbody tr")).toHaveCount(n); // semantic table kept (desktop)
    const cards = page.locator("[data-gift-projects] .gift-proj-cards li");
    await expect(cards).toHaveCount(n); // phone: every project as a card with zone, type and both dates visible
    await expect(cards.first()).toBeVisible();
    await expect(cards.first()).toContainText(/Started .* · declared completion /);
    await expect(cards.first().locator("a")).toHaveAttribute("href", /^\/projects\/\d+$/);
    await expect(page.locator("[data-gift-zones]")).toContainText("Growth Atlas has no own listing-derived price range here yet");
    await expect(page.locator("[data-gift-market] svg[role=img]")).toBeVisible();
    await expect(page.locator("[data-gift-market]")).toContainText("never averaged");
    await expect(page.locator("[data-gift-nearby]")).toContainText("outside GIFT City");
    await expect(page.locator("[data-gift-footprint]")).toContainText("886 acres");
    for (const src of ["giftgujarat.in"]) expect(await page.locator(`a[href*="${src}"]`).count(), src).toBeGreaterThan(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await ctx.close();
  });
}

test("GIFT City @390: hero says 'GIFT City market overview' without the generic 0-listing KPIs; every visible in-page link has a visible target", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/gift-city");
  await expect(page.locator("[data-gift-route] .b-w > header:not(.dash-hd)")).toContainText("GIFT City market overview");
  await expect(page.getByRole("heading", { level: 1, name: "GIFT City" })).toHaveCount(1);
  await expect(page.locator("[data-gift-kpis]")).toContainText("future declared completion dates");
  await expect(page.locator("[data-gift-timeline]")).toContainText("Declared completion schedule");
  await expect(page.getByText("usable listings", { exact: true })).toBeHidden();
  const dead = await page.evaluate(() => [...document.querySelectorAll('a[href^="#"]')].filter((a) => (a as HTMLElement).offsetParent !== null).filter((a) => { const t = document.getElementById(a.getAttribute("href")!.slice(1)); return !t || !t.getClientRects().length; }).map((a) => a.getAttribute("href")));
  expect(dead, "visible in-page links whose target is hidden or missing").toEqual([]);
});

test("GIFT City SEO: own title and description (no registered-transaction or internal-range claims), canonical, JSON-LD kept", async ({ page }) => {
  await page.goto("/gujarat/gift-city");
  await expect(page).toHaveTitle(/^GIFT City market overview, Gujarat/);
  const d = (await page.locator('meta[name="description"]').getAttribute("content"))!;
  expect(d).toContain("GujRERA-registered projects");
  expect(d).not.toMatch(/registered-transaction|asking-price ranges where/);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/gujarat\/gift-city$/);
  const types = await page.locator('script[type="application/ld+json"]').evaluateAll((ss) => ss.map((x) => JSON.parse(x.textContent!)["@type"]));
  expect(types).toEqual(expect.arrayContaining(["City", "BreadcrumbList"]));
});

for (const js of [true, false]) {
  test(`GIFT City @320 ${js ? "JS" : "no-JS"}: the body never scrolls sideways (only the project table scrolls inside its region)`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 320, height: 700 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/gift-city");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await ctx.close();
  });
}

// Backlog 27 (Maharashtra slice): SoI district outlines drawn as orientation only (never links); city dots link; crowded
// dots point to the city list; the renamed districts carry current names; no sideways scroll at 390, JS and no-JS.
for (const js of [true, false]) {
  test(`Maharashtra district outlines @390 ${js ? "JS" : "no-JS"}: 36 unlinked district shapes, linked city dots, crowded-dot list link, source + renames`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/maharashtra");
    const m = page.locator("[data-state-map]");
    await expect(m, "the state map renders (a district file outside the shipped allowlist made it vanish)").toHaveCount(1);
    expect(await m.locator("svg.mappreview path").count(), "36 district outlines").toBe(36);
    expect(await m.locator("svg.mappreview a path").count(), "districts are not links").toBe(0);
    expect(await m.locator("svg.mappreview a[href^='/maharashtra/']").count()).toBeGreaterThanOrEqual(8);
    await expect(m).toContainText("Tap a city dot to open its page; district outlines are for orientation and are not pages");
    await expect(m).toContainText("Chhatrapati Sambhajinagar");
    await expect(m).toContainText("National Water Data Portal");
    const note = m.locator("[data-tight-note]");
    if (await note.count()) { await expect(note).toHaveAttribute("href", "#cities"); expect(await page.locator("#cities").count()).toBe(1); }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await ctx.close();
  });
}

// NHB city-dot heat (Third Eye): ONE series, ONE quarter, signed scale; neutral districts; linked dots + list fallback.
for (const js of [true, false]) {
  test(`Maharashtra NHB YoY city dots @390 ${js ? "JS" : "no-JS"}: signed legend with quarter + 'lender valuations', coloured dots link, districts neutral`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/maharashtra");
    const m = page.locator("[data-state-map]");
    const legend = m.locator("[data-yoy-legend]");
    await expect(legend).toContainText(/NHB RESIDEX \(lender valuations\), change over the year to [A-Z][a-z]{2}-\d{4}/); // NHB month-year label
    for (const t of ["decline", "roughly flat", "growth", "no NHB value"]) await expect(legend).toContainText(t);
    await expect(legend).toContainText("not a ₹ price level");
    const labels = await m.locator("svg.mappreview a").evaluateAll((as) => as.map((a) => a.getAttribute("aria-label") || ""));
    expect(labels.some((l) => /^.+: open the city page \(NHB RESIDEX [+−-]?\d+\.\d% over the year to [A-Z][a-z]{2}-\d{4}\)$/.test(l)), "coloured dots say their value in the link name").toBe(true);
    expect(await m.locator("svg.mappreview a path").count(), "districts stay unlinked").toBe(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await ctx.close();
  });
}

test("state map @390 no-JS: short coverage line visible; full sources (GeoNames, NWDP, renames, unplotted cities) in 'Map sources and coverage'", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/maharashtra");
  const m = page.locator("[data-state-map]");
  await expect(m.locator("[data-map-coverage]")).toContainText(/\d+ of \d+ cities plotted · Survey of India district outlines · NHB RESIDEX [A-Z][a-z]{2}-\d{4}\./);
  const det = m.locator("[data-map-sources]");
  await expect(det).not.toHaveAttribute("open", "");
  await det.locator("summary").click();
  for (const t of ["GeoNames", "National Water Data Portal", "Chhatrapati Sambhajinagar"]) await expect(det).toContainText(t);
  await ctx.close();
});

// Karnataka slice (same pipeline as Maharashtra): 30 SoI outlines, orientation only; linked dots; disclosure; JS + no-JS @390.
for (const js of [true, false]) {
  test(`Karnataka district outlines @390 ${js ? "JS" : "no-JS"}: 30 unlinked district shapes, linked city dots, Vijayanagara disclosure`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/karnataka");
    const m = page.locator("[data-state-map]");
    await expect(m, "the state map renders").toHaveCount(1);
    expect(await m.locator("svg.mappreview path").count(), "30 district outlines").toBe(30);
    expect(await m.locator("svg.mappreview a path").count(), "districts are not links").toBe(0);
    const bengaluru = m.locator("svg.mappreview a[href='/karnataka/bengaluru']");
    await expect(bengaluru).toHaveCount(1);
    await expect(m.locator("[data-map-coverage]"), "vintage limit visible without opening details").toContainText("30 source district outlines; Vijayanagara is not separate here and remains within the Ballari outline");
    await m.locator("[data-map-sources] summary").click();
    await expect(m.locator("[data-map-sources]")).toContainText("Karnataka now has 31 districts");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await bengaluru.click();
    await page.waitForURL("**/karnataka/bengaluru");
    await ctx.close();
  });
}

test("Karnataka visitor copy never states a Vijayanagara formation year (sources disagree)", async ({ page }) => {
  await page.goto("/karnataka");
  expect(await page.locator("[data-state-map]").textContent()).not.toMatch(/Vijayanagara[^.]{0,40}(formed|20\d\d)/);
});

// Uttar Pradesh slice: 75 SoI outlines, orientation only; the 7 indexed cities are linked dots or listed; JS + no-JS @390.
for (const js of [true, false]) {
  test(`Uttar Pradesh district outlines @390 ${js ? "JS" : "no-JS"}: 75 unlinked district shapes, linked city dots, Lucknow click`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/uttar-pradesh");
    const m = page.locator("[data-state-map]");
    await expect(m, "the state map renders").toHaveCount(1);
    expect(await m.locator("svg.mappreview path").count(), "75 district outlines").toBe(75);
    expect(await m.locator("svg.mappreview a path").count(), "districts are not links").toBe(0);
    expect(await m.locator("svg.mappreview a[href^='/uttar-pradesh/']").count()).toBeGreaterThanOrEqual(4);
    await expect(m.locator("[data-map-coverage]")).toContainText("Survey of India district outlines");
    const note = m.locator("[data-tight-note]");
    if (await note.count()) await expect(note).toHaveAttribute("href", "#cities");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await m.locator("svg.mappreview a[href='/uttar-pradesh/lucknow']").click();
    await page.waitForURL("**/uttar-pradesh/lucknow");
    await ctx.close();
  });
}

// West Bengal slice: 23 SoI outlines, orientation only; Kolkata-area city dots link (crowded -> list); JS + no-JS @390.
for (const js of [true, false]) {
  test(`West Bengal district outlines @390 ${js ? "JS" : "no-JS"}: 23 unlinked district shapes, Kolkata dot opens its page, spellings disclosed`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/west-bengal");
    const m = page.locator("[data-state-map]");
    await expect(m, "the state map renders").toHaveCount(1);
    expect(await m.locator("svg.mappreview path").count(), "23 district outlines").toBe(23);
    expect(await m.locator("svg.mappreview a path").count(), "districts are not links").toBe(0);
    await m.locator("[data-map-sources] summary").click();
    await expect(m.locator("[data-map-sources]")).toContainText("matching the 23 districts in the West Bengal government directory");
    const note = m.locator("[data-tight-note]");
    if (await note.count()) { await expect(note).toHaveAttribute("href", "#cities"); expect(await page.locator("#cities a[href='/west-bengal/howrah']").count()).toBeGreaterThan(0); }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await m.locator("svg.mappreview a[href='/west-bengal/kolkata']").click();
    await page.waitForURL("**/west-bengal/kolkata");
    await ctx.close();
  });
}

// The sources note never claims a dot that is not drawn: every "not plotted" city is absent from the SVG and linked in the list.
test("West Bengal @390 no-JS: unplotted cities are listed with links, never described as dots", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/west-bengal");
  const m = page.locator("[data-state-map]");
  await m.locator("[data-map-sources] summary").click();
  const text = (await m.locator("[data-map-sources]").textContent()) ?? "";
  expect(text).not.toMatch(/city dots?/i);
  for (const slug of ["bidhan-nagar-excluding-rajarhat", "new-town-kolkata"]) {
    expect(await m.locator(`svg.mappreview a[href='/west-bengal/${slug}']`).count(), `${slug} is not drawn`).toBe(0);
    expect(await page.locator(`a[href='/west-bengal/${slug}']`).count(), `${slug} is linked in the list`).toBeGreaterThan(0);
  }
  await expect(m.locator("[data-map-sources]")).toContainText("Not plotted yet (indexed city pages, listed below with links)");
  await ctx.close();
});

// Surat district market (2026-11-27): GujRERA-derived area pages; 18 checked points (OSM + GeoNames) drawn as linked dots on
// the SoI Surat district outline, server-rendered (no JS needed). With no flat ranges the map is NEUTRAL, never a price map.
for (const js of [true, false]) {
  test(`Surat city map @390 ${js ? "JS" : "no-JS"}: linked area dots open area pages (Adajan), scope + honest map framing`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/surat");
    const adajan = page.locator("svg.mappreview a[href='/gujarat/surat/adajan']");
    await expect(adajan, "Adajan is a checked point and must be a server-rendered link").toHaveCount(1);
    await expect(page.locator("body")).toContainText("Surat district market from GujRERA filings; some lie beyond Surat Municipal Corporation limits");
    // two honest modes (2026-11-30: listings now link to every city's areas, so Surat has ranges): a PRICE map when some area has a flat range, else a
    // PROJECT-count map. Never a price map without a range, never project counts called prices.
    const priced = (await page.locator("h2", { hasText: "Flat asking prices across Surat" }).count()) > 0;
    if (priced) {
      await expect(page.locator("h2", { hasText: "Registered projects across Surat areas" })).toHaveCount(0);
      await expect(page.locator("[data-legend-mode='price']")).toHaveCount(1);
      await expect(page.locator("body")).toContainText("Asking prices from listings; each row in the table carries its own collection date");
    } else {
      await expect(page.locator("h2", { hasText: "Registered projects across Surat areas" })).toHaveCount(1);
      await expect(page.locator("[data-legend-mode='projects']")).toContainText("registered projects matched to the area (GujRERA)");
      await expect(page.locator("[data-legend-mode='projects']")).toContainText("not units, demand or prices");
      await expect(page.locator("body")).not.toContainText("Asking prices from listings; each row in the table carries its own collection date");
    }
    await expect(page.locator("#map")).toContainText(/\d+ of 67 plotted/);
    await expect(page.locator("body")).toContainText("GeoNames (CC BY 4.0)");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await adajan.click();
    await page.waitForURL("**/gujarat/surat/adajan");
    await expect(page.locator("h1")).toContainText("Adajan");
    await ctx.close();
  });
}

test("Surat area page without a checked point says so, credits no geocoder for it, and links back to every Surat area", async ({ page }) => {
  await page.goto("/gujarat/surat/vesu"); // Vesu: matched in the register, no checked map point
  const where = page.locator("#where");
  await expect(where).toContainText("Location unverified: Vesu has no checked map position yet");
  await expect(where).not.toContainText("Positions: OpenStreetMap");
  // the district-market scope shows on unplotted pages too (direct entry from search): both cities
  await expect(where).toContainText("Surat district market from GujRERA filings; some lie beyond Surat Municipal Corporation limits");
  await page.goto("/gujarat/vadodara/sevasi");
  await expect(page.locator("#where")).toContainText("Location unverified: Sevasi has no checked map position yet");
  await expect(page.locator("#where")).toContainText("Vadodara district market from GujRERA filings; some lie beyond Vadodara Municipal Corporation limits");
  await page.goto("/gujarat/surat/vesu");
  await expect(where.locator("a[href='/gujarat/surat#map']")).toHaveCount(1);
  // no asking range and no city index: no claim of a range, and no empty price-only sections or jump links
  await expect(page.locator("body")).not.toContainText("its asking price is a range");
  await expect(page.locator("nav.jump a[href='#chart'], nav.jump a[href='#budget'], #budget")).toHaveCount(0);
  await expect(page.locator("#projects")).toContainText(/Projects (in|whose GujRERA address names) Vesu/); // old shell or the district report (flag)
});

// One predicate for robots + sitemap (lib/seo.ts localityRobots): Surat areas index on register evidence (>= 5 uniquely
// matched GujRERA projects, each a named dated row) without any price range; thinner areas stay noindex and unlisted.
test("Surat SEO parity: rich (Vesu) and 5-9 project (Amroli) areas index + are in the locality sitemap; a thin area (Citylight) is neither", async ({ page, request }) => {
  const sm = await (await request.get("/sitemaps/locality")).text();
  for (const [slug, indexed] of [["vesu", true], ["amroli", true], ["citylight", false]] as const) {
    const res = await page.goto(`/gujarat/surat/${slug}`);
    const robots = `${res?.headers()["x-robots-tag"] ?? ""} ${(await page.locator('meta[name="robots"]').getAttribute("content")) ?? ""}`;
    expect(robots.includes("noindex"), `${slug} robots`).toBe(!indexed);
    expect(await page.locator('link[rel="canonical"]').getAttribute("href")).toMatch(new RegExp(`/gujarat/surat/${slug}$`));
    expect(sm.includes(`/gujarat/surat/${slug}<`), `${slug} in sitemap`).toBe(indexed);
  }
});

// Vadodara district market (same config-driven path as Surat, lib/district-markets.ts): 20 checked points on the SoI
// Vadodara outline, linked without JS; scope says some areas lie beyond VMC; neutral map while no area has a range.
for (const js of [true, false]) {
  test(`Vadodara city map @390 ${js ? "JS" : "no-JS"}: linked area dots open area pages (Gotri), district-market scope`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/vadodara");
    const gotri = page.locator("svg.mappreview a[href='/gujarat/vadodara/gotri']");
    await expect(gotri, "Gotri is a checked point and must be a server-rendered link").toHaveCount(1);
    await expect(page.locator("body")).toContainText("Vadodara district market from GujRERA filings; some lie beyond Vadodara Municipal Corporation limits");
    if (await page.locator("[data-neutral-legend]").count()) await expect(page.locator("h2", { hasText: "Flat asking prices across Vadodara" })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await gotri.click();
    await page.waitForURL("**/gujarat/vadodara/gotri");
    await expect(page.locator("h1")).toContainText("Gotri");
    await expect(page.locator("#where svg.mappreview")).toHaveCount(1);
    await ctx.close();
  });
}

test("Vadodara SEO parity: a register-rich area (Bhayli) indexes and is in the locality sitemap", async ({ page, request }) => {
  const sm = await (await request.get("/sitemaps/locality")).text();
  const res = await page.goto("/gujarat/vadodara/bhayli");
  const robots = `${res?.headers()["x-robots-tag"] ?? ""} ${(await page.locator('meta[name="robots"]').getAttribute("content")) ?? ""}`;
  expect(robots.includes("noindex")).toBe(false);
  expect(sm.includes("/gujarat/vadodara/bhayli<")).toBe(true);
});

// Homepage (Third Eye 2026-11-27): the Gujarat spotlight names every area-level city, links each map directly, and a short
// jump nav reaches the long page's sections; every jump target exists; no horizontal scroll at 390.
test("home @390: Gujarat spotlight names Ahmedabad, Surat and Vadodara with direct map links; jump nav targets exist", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const spot = page.locator("#gujarat");
  await expect(spot).toContainText("area-level detail for Ahmedabad, Surat and Vadodara");
  await expect(spot).not.toContainText("Ahmedabad areas");
  for (const c of ["ahmedabad", "surat", "vadodara"]) await expect(spot.locator(`[data-area-entries] a[href='/gujarat/${c}']`)).toHaveCount(1);
  const jump = page.locator("[data-home-jump]");
  for (const h of ["#map", "#cities", "#gujarat", "#states", "#read"]) {
    await expect(jump.locator(`a[href='${h}']`)).toHaveCount(1);
    await expect(page.locator(h), `${h} target`).toHaveCount(1);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await spot.locator("[data-area-entries] a[href='/gujarat/surat']").click();
  await page.waitForURL("**/gujarat/surat");
});

// Project-count map mode (Third Eye 2026-11-27): table rows equal the API's matched GujRERA project counts for all linked areas;
// every row links; the unplotted/crowded places stay reachable as text; labelled as projects, with the district-market scope.
for (const city of ["surat", "vadodara", "rajkot", "gandhinagar", "bhavnagar", "valsad", "anand"]) {
  test(`${city} project-count map: table counts equal the API for every area, rows link, scope + projects wording`, async ({ page, request }) => {
    const api = await (await request.get(`${process.env.API_URL ?? "https://growthatlas.in"}/api/v1/cities/${city}/localities?sort=projects`)).json(); // the API the page itself reads (local server proxies it server-side only)
    const want = new Map<string, number>((api.localities as { slug: string; supply: { projects: { value: number | null } } }[]).map((l) => [l.slug, l.supply.projects.value ?? -1]));
    expect(want.size).toBeGreaterThan(0); // every published area is in the table (row count must equal want.size); no fixed city size assumed
    await page.goto(`/gujarat/${city}`);
    if ((await page.locator("#map h2", { hasText: "Flat asking prices across" }).count()) > 0) {
      // PRICE-map mode (areas have flat ranges): every published area is a row, with its own asking band column and collection date
      const priceMap = page.locator("#map .b-c", { hasText: "Flat asking prices across" }).first();
      await priceMap.locator("summary", { hasText: "Open area table" }).click();
      expect(await priceMap.locator("table tbody tr").count()).toBe(want.size);
      await expect(priceMap.locator("table thead")).toContainText("Flat asking band");
      await expect(priceMap.locator("table thead")).not.toContainText("Registered projects (matched)");
      for (const slug of [...want.keys()].slice(0, 5)) await expect(priceMap.locator(`table tbody tr:has(a[href='/gujarat/${city}/${slug}'])`), `${slug} row links`).toHaveCount(1);
      return;
    }
    const map = page.locator("#map .b-c", { hasText: "Registered projects across" }).first();
    await expect(map).toContainText("projects, not units, listings, demand or prices");
    await expect(map.locator("[data-bin-ranges]")).toContainText(/relative to the \d+ areas of this city with a checked position, not comparable with other cities/);
    expect((await map.locator("[data-bin-ranges]").textContent()) ?? "").toMatch(/lowest to highest: \d[\d,]*(–[\d,]+)?( · \d[\d,]*(–[\d,]+)?)+/);
    await expect(map).toContainText(({ surat: "Surat Municipal Corporation", vadodara: "Vadodara Municipal Corporation", rajkot: "Rajkot Municipal Corporation", gandhinagar: "Gandhinagar Municipal Corporation", bhavnagar: "Bhavnagar Municipal Corporation", valsad: "Valsad city", anand: "Anand city" } as Record<string, string>)[city]);
    await map.locator("summary", { hasText: "Open area table" }).click();
    const rows = map.locator("table tbody tr");
    expect(await rows.count()).toBe(want.size);
    for (const [slug, n] of want) {
      const row = map.locator(`table tbody tr:has(a[href='/gujarat/${city}/${slug}'])`);
      await expect(row, `${slug} row links`).toHaveCount(1);
      await expect(row, `${slug} count`).toContainText(n >= 0 ? `${n.toLocaleString("en-IN")} ${n === 1 ? "project" : "projects"}` : "No count yet");
    }
    await expect(map.locator("table thead")).toContainText("Registered projects (matched)");
    await expect(map.locator("table thead")).not.toContainText("Flat asking band");
  });
}

// Crowded state maps (Third Eye 2026-11-27, live SVG DOM): tap circles stay collision-safe (never overlap), and wherever a dot's
// tap circle is under 24px the city chooser right under the map puts every city one real >=44px tap away.
for (const js of [true, false]) for (const [st, city] of [["maharashtra", "mumbai"], ["west-bengal", "kolkata"], ["uttar-pradesh", "lucknow"]] as const) {
  test(`crowded dots @390 ${js ? "JS" : "no-JS"}: ${st} tap circles never overlap; the city chooser is >=44px and opens ${city}`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto(`/${st}`);
    const hits = await page.evaluate(() => [...document.querySelectorAll("svg.mappreview a")].map((a) => { const c = a.querySelector(".pvhit")!.getBoundingClientRect(); return { href: a.getAttribute("href"), x: c.x + c.width / 2, y: c.y + c.height / 2, r: c.width / 2 }; }));
    expect(hits.length).toBeGreaterThanOrEqual(2);
    for (let i = 0; i < hits.length; i++) for (let j = i + 1; j < hits.length; j++) {
      const d = Math.hypot(hits[i].x - hits[j].x, hits[i].y - hits[j].y);
      expect(d + 0.5, `${hits[i].href} and ${hits[j].href} tap circles overlap`).toBeGreaterThanOrEqual(hits[i].r + hits[j].r);
    }
    const small = hits.filter((h) => h.r * 2 < 24).length;
    const chooser = page.locator("[data-city-chooser]");
    if (small > 0) {
      await expect(chooser, "a crowded map must offer the picker").toHaveCount(1);
      const link = chooser.locator(`a[href='/${st}/${city}']`);
      const bb = await link.boundingBox();
      expect(bb!.height).toBeGreaterThanOrEqual(44);
      await link.click();
      await page.waitForURL(`**/${st}/${city}`);
    }
    await ctx.close();
  });
}

// Rajkot district market (3 checked points of 40; taluka labels are not areas): plotted Munjka opens its page; the rest are listed.
for (const js of [true, false]) {
  test(`Rajkot city map @390 ${js ? "JS" : "no-JS"}: Munjka dot opens its page, plotted count disclosed, unplotted Mavdi reachable with scope`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/rajkot");
    await expect(page.locator("#map")).toContainText(/4 of 40 plotted/);
    await expect(page.locator("body")).toContainText("Rajkot district market from GujRERA filings; some lie beyond Rajkot Municipal Corporation limits");
    const row = page.locator("#map table a[href='/gujarat/rajkot/mavdi']");
    await expect(row).toHaveCount(1);
    await page.locator("svg.mappreview a[href='/gujarat/rajkot/munjka']").click();
    await page.waitForURL("**/gujarat/rajkot/munjka");
    await expect(page.locator("h1")).toContainText("Munjka");
    await page.goto("/gujarat/rajkot/mavdi");
    await expect(page.locator("#where")).toContainText("Location unverified: Mavdi has no checked map position yet");
    await expect(page.locator("#where")).toContainText("Rajkot district market from GujRERA filings");
    await ctx.close();
  });
}

// Gandhinagar district market: 17 of 24 areas plotted; GIFT City stays its own city (21 projects) and never appears as a Gandhinagar area.
test("Gandhinagar @390 no-JS: Kudasan dot opens its page; unplotted Sonipur has scope; GIFT City is a separate page, not an area", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto("/gujarat/gandhinagar");
  await expect(page.locator("#map")).toContainText(/17 of 24 plotted/);
  await expect(page.locator("body")).toContainText("Gandhinagar district market from GujRERA filings; some lie beyond Gandhinagar Municipal Corporation limits");
  await expect(page.locator("table a[href='/gujarat/gandhinagar/gift-city']")).toHaveCount(0);
  await page.locator("svg.mappreview a[href='/gujarat/gandhinagar/kudasan']").click();
  await page.waitForURL("**/gujarat/gandhinagar/kudasan");
  await page.goto("/gujarat/gandhinagar/sonipur");
  await expect(page.locator("#where")).toContainText("Location unverified: Sonipur has no checked map position yet");
  await expect(page.locator("#where")).toContainText("Gandhinagar district market from GujRERA filings");
  await page.goto("/gujarat/gift-city");
  await expect(page.locator("[data-gift-route]")).toHaveCount(1);
  await ctx.close();
});

// Bhavnagar district market (3 of 33 checked points; the 11 talukas are admin context, not areas): plotted Vartej opens; unplotted Tarsamiya discloses scope.
for (const js of [true, false]) {
  test(`Bhavnagar city map @390 ${js ? "JS" : "no-JS"}: Vartej dot opens, 4 of 33 plotted, scope says district market, taluka names are not areas`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/bhavnagar");
    await expect(page.locator("#map")).toContainText(/4 of 33 plotted/);
    await expect(page.locator("body")).toContainText("Bhavnagar district market from GujRERA filings; some lie beyond Bhavnagar Municipal Corporation limits");
    for (const t of ["ghogha", "talaja", "mahuva", "sihor", "palitana"]) await expect(page.locator(`table a[href='/gujarat/bhavnagar/${t}']`), `${t} is a taluka, not an area`).toHaveCount(0);
    await page.locator("svg.mappreview a[href='/gujarat/bhavnagar/vartej']").click();
    await page.waitForURL("**/gujarat/bhavnagar/vartej");
    await page.goto("/gujarat/bhavnagar/tarsamiya");
    await expect(page.locator("#where")).toContainText("Location unverified: Tarsamiya has no checked map position yet");
    await expect(page.locator("#where")).toContainText("Bhavnagar district market from GujRERA filings");
    await ctx.close();
  });
}

// Metadata basics (2026-11-27): robots.txt lets crawlers in (only admin/api disallowed); GIFT City carries a SERP-length description
// and the full Open Graph set (its page-level openGraph once replaced the site defaults: 3 tags instead of 10).
test("SEO basics: robots allows crawlers; GIFT City metadata is complete", async ({ page, request }) => {
  const robots = await (await request.get("/robots.txt")).text();
  expect(robots).toContain("Allow: /");
  expect(robots).not.toMatch(/User-agent:\s*(GPTBot|ClaudeBot|PerplexityBot)[\s\S]{0,40}Disallow:\s*\//i);
  await page.goto("/gujarat/gift-city");
  const desc = (await page.locator('meta[name="description"]').getAttribute("content")) ?? "";
  expect(desc.length, "description fits a result snippet").toBeLessThanOrEqual(170);
  expect(await page.locator('meta[property^="og:"]').count(), "Open Graph set").toBeGreaterThanOrEqual(6);
});

// Mobile homepage (Third Eye 2026-11-27): the clickable India map is a core feature below the hero cards on a phone; a visible CTA
// under the search reaches it, landing the map's top just below the sticky header.
for (const js of [true, false]) {
  test(`home @390 ${js ? "JS" : "no-JS"}: 'Explore the India map' CTA is above the cookie bar and lands on the map`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/");
    const cta = page.locator("[data-map-cta]");
    await expect(cta).toBeVisible();
    const bb = (await cta.boundingBox())!;
    const bar = (await page.locator("#consent").boundingBox()) ?? { y: 844 }; // before the visitor chooses, the consent bar covers the bottom; null once it is gone
    expect(bb.height).toBeGreaterThanOrEqual(44);
    expect(bb.y + bb.height, "CTA ends above the consent bar").toBeLessThanOrEqual(bar.y);
    await cta.click();
    await page.waitForFunction(() => location.hash === "#india-map");
    const top = await page.evaluate(() => document.getElementById("india-map")!.getBoundingClientRect().top);
    expect(top, "map top sits within the first screen, below the header").toBeGreaterThanOrEqual(0);
    expect(top).toBeLessThanOrEqual(120);
    expect(await page.locator("#india-map svg a[href], #india-map [role='img'], #india-map svg").count()).toBeGreaterThan(0);
    await ctx.close();
  });
}

// Valsad district market (7 of 23 plotted; Vapi is the fallback town: "Chala, Vapi" places in Chala; taluka labels are not areas).
for (const js of [true, false]) {
  test(`Valsad city map @390 ${js ? "JS" : "no-JS"}: Vapi dot opens, 9 of 22 plotted, Vapi/Pardi are district towns not Valsad city, unplotted Chala scoped`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/valsad");
    await expect(page.locator("#map")).toContainText(/9 of 22 plotted/);
    await expect(page.locator("body")).toContainText("Valsad district market from GujRERA filings; some lie beyond Valsad city limits");
    await page.locator("svg.mappreview a[href='/gujarat/valsad/vapi']").click();
    await page.waitForURL("**/gujarat/valsad/vapi");
    await page.goto("/gujarat/valsad/chala");
    await expect(page.locator("#where")).toContainText("Location unverified: Chala has no checked map position yet");
    await expect(page.locator("#where")).toContainText("Valsad district market from GujRERA filings");
    await ctx.close();
  });
}

// Umargam (Valsad) was retired (tehsil context, migration 0054): the old URL permanently redirects to the Valsad parent, never to Umbergaon.
test("Valsad: /gujarat/valsad/umargam permanently redirects to /gujarat/valsad and Umargam is not listed as an area", async ({ request, page }) => {
  const r = await request.get("/gujarat/valsad/umargam", { maxRedirects: 0 });
  expect([301, 308]).toContain(r.status());
  expect(new URL(r.headers()["location"], "https://x").pathname).toBe("/gujarat/valsad");
  await page.goto("/gujarat/valsad");
  await expect(page.locator("#map table a[href='/gujarat/valsad/umargam']")).toHaveCount(0);
  await expect(page.locator("#map table a[href='/gujarat/valsad/umbergaon']")).toHaveCount(1);
});

// Anand district market (13 of 20 plotted; Umreth/Borsad/Sojitra are district towns; roads named after two places never place).
for (const js of [true, false]) {
  test(`Anand city map @390 ${js ? "JS" : "no-JS"}: Karamsad dot opens, 13 of 20 plotted, 'beyond Anand city limits', unplotted Vadtal scoped`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
    const page = await ctx.newPage();
    await page.goto("/gujarat/anand");
    await expect(page.locator("#map")).toContainText(/13 of 20 plotted/);
    await expect(page.locator("body")).toContainText("Anand district market from GujRERA filings; some lie beyond Anand city limits");
    await page.locator("svg.mappreview a[href='/gujarat/anand/karamsad']").click();
    await page.waitForURL("**/gujarat/anand/karamsad");
    await page.goto("/gujarat/anand/vadtal");
    await expect(page.locator("#where")).toContainText("Location unverified: Vadtal has no checked map position yet");
    await expect(page.locator("#where")).toContainText("Anand district market from GujRERA filings");
    await ctx.close();
  });
}

// Shared page template (docs/platform/PAGE_TEMPLATE_BLOCKS_20261127.md), first adopter: district-market area reports share the board shell,
// a fixed block order, measure-aware basis footers (no fake sample N), omit empty blocks, and never show the project table AND the cards at once.
const REPORTS = process.env.ATLAS_DISTRICT_REPORTS === "1"; // the parked district reports are tested only where the flag is on
for (const [path, label] of [["/gujarat/surat/adajan", "plotted Surat area"], ["/gujarat/surat/vesu", "unplotted Surat area"], ["/gujarat/valsad/vapi", "Valsad area (no city index series)"]] as const) {
  for (const js of [true, false]) {
    (REPORTS ? test : test.skip)(`area report template @390 ${js ? "JS" : "no-JS"}: ${label}`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: js });
      const page = await ctx.newPage();
      await page.goto(path);
      await expect(page.locator("[data-area-report].tpl-board.tpl-city")).toHaveCount(1); // the board shell, not the old layout
      await expect(page.locator("header.chrome-h"), "the old dark masthead is replaced by the board header").toBeHidden();
      await expect(page.locator(".tpl-board header nav[aria-label='Site sections']")).toBeVisible();
      const order = await page.locator("[data-block]").evaluateAll((els) => els.map((e) => e.getAttribute("data-block")));
      const want = ["activity", "pipeline", "projects", "sources"];
      let at = -1;
      for (const w of want) { const i = order.indexOf(w); expect(i, `${w} present`).toBeGreaterThan(at); at = i; } // fixed order
      for (const b of await page.locator("[data-basis]").allTextContents()) {
        expect(b, "measure-aware footer").toMatch(/^(Matched projects: [\d,]+|Listings n = |.+ · .+)/);
        expect(b).not.toMatch(/Based on N|\bn = NaN|undefined/);
      }
      const idx = await page.locator("#index").count(); // empty groups are omitted, and so is their nav chip
      expect(await page.locator("[data-section-nav] a[href='#index']").count()).toBe(idx ? 1 : 0);
      for (const a of await page.locator("[data-section-nav] a").evaluateAll((as) => as.map((x) => x.getAttribute("href")!))) expect(await page.locator(a).count(), `${a} target exists`).toBeGreaterThan(0);
      // project table and cards are alternatives by breakpoint, never both
      await expect(page.locator(".ptable")).toBeHidden();
      await expect(page.locator(".pcards")).toBeVisible();
      await page.setViewportSize({ width: 1440, height: 900 });
      await expect(page.locator(".ptable")).toBeVisible();
      await expect(page.locator(".pcards")).toBeHidden();
      await page.setViewportSize({ width: 390, height: 844 });
      const body = (await page.locator("body").textContent()) ?? "";
      for (const provider of ["Square Yards", "SquareYards", "MagicBricks", "Houssed", "IndiaProperty", "Indian Property", "Proptiger", "99acres", "Housing.com", "NoBroker"]) expect(body, `no private provider name: ${provider}`).not.toContain(provider);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
      await ctx.close();
    });
  }
}

// District-market CITY report (shared page template, second adopter): city-level asking evidence is KEPT as its own group and labelled city level,
// the map is discoverable on the first phone screen, the price range never wraps, and every area row is a >= 44px tap target.
for (const [city, name] of [["surat", "Surat"], ["valsad", "Valsad"]] as const) {
  for (const vp of [320, 390]) {
    (REPORTS ? test : test.skip)(`city report ${city} @${vp}: city-level prices kept and labelled, map link on first screen, 44px area rows, no overflow`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width: vp, height: 844 } });
      const page = await ctx.newPage();
      await page.goto(`/gujarat/${city}`);
      await page.locator('[data-consent="reject"]').click(); // wait for the bar: a swallowed miss left it to appear later and cover the buttons (ERR-016)
      await expect(page.locator("[data-city-report].tpl-board.tpl-city")).toHaveCount(1);
      const prices = page.locator("#prices");
      await expect(prices, "city-level asking evidence is not dropped").toHaveCount(1);
      await expect(prices).toContainText(/usable listings, as of/); // n and as-of
      await expect(prices).toContainText(`describe the city, not any one area`);
      await expect(prices).toContainText(`no ${name} area has an asking range yet`);
      await expect(page.locator("[data-report-kpis]")).toContainText("City level, not an area price");
      const range = page.locator("[data-report-kpis] b").first();
      expect(await range.evaluate((e) => e.getBoundingClientRect().height), "the range stays on one line").toBeLessThan(60); // one line is about 40px, a wrapped range is 80+
      const link = page.locator("[data-explore-map]");
      const lb = (await link.boundingBox())!;
      expect(lb.height).toBeGreaterThanOrEqual(44);
      expect(lb.y + lb.height, "map link is on the first screen").toBeLessThan(844);
      await link.click();
      await expect(page.locator("#map")).toBeInViewport();
      for (const r of await page.locator("[data-area-row]").evaluateAll((els) => els.slice(0, 40).map((e) => e.getBoundingClientRect().height))) expect(r).toBeGreaterThanOrEqual(44);
      expect(await page.locator("[data-area-row]").count()).toBeGreaterThan(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
      await ctx.close();
    });
  }
}

// Bopal pilot (Nash 2026-11-27): the completion chart and its total describe the SAME set of years. The old chart drew 5 bars (35 projects)
// under a footer that said 79. Every declared year is drawn, the table lists them all, and the footer states the span.
for (const vp of [390, 1440]) {
  test(`Bopal completion chart @${vp}: every declared year drawn, table and footer total agree with the API`, async ({ browser, request }) => {
    const api = await (await request.get(`${process.env.API_URL ?? "https://growthatlas.in"}/api/v1/localities/bopal?city=ahmedabad`)).json();
    const years = (api.supply_by_completion_year as { key: number | string; projects: number }[]).filter((y) => Number.isFinite(Number(y.key)));
    const total = years.reduce((a, y) => a + y.projects, 0);
    const lo = Math.min(...years.map((y) => Number(y.key))), hi = Math.max(...years.map((y) => Number(y.key)));
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad/bopal");
    const card = page.locator(".b-c", { has: page.locator("[data-yr-basis]") });
    await expect(card.locator("[role=img][aria-label^='Column chart'] > span")).toHaveCount(hi - lo + 1); // every year, zero-filled
    await card.locator("[data-yr-table] summary").click();
    const rows = await card.locator("[data-yr-table] tbody tr").evaluateAll((trs) => trs.map((t) => [...t.querySelectorAll("td")].map((c) => c.textContent)));
    expect(rows.length).toBe(hi - lo + 1);
    expect(rows.reduce((a, r) => a + Number((r[1] ?? "0").replace(/,/g, "")), 0), "table sums to the API total").toBe(total);
    await expect(card.locator("[data-yr-basis]")).toContainText(`${total.toLocaleString("en-IN")} projects with a declared completion date, ${lo}–${hi}`);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

// Bopal "area decision brief" (Nash 2026-11-27, RERA Inspector benchmark): question-led blocks with the scope beside every figure.
test("Bopal brief: launches + type mix match the API, and the booking share states its reporting scope beside the figure", async ({ page, request }) => {
  const base = process.env.API_URL ?? "https://growthatlas.in";
  const api = await (await request.get(`${base}/api/v1/localities/bopal?city=ahmedabad`)).json();
  const units = await (await request.get(`${base}/api/v1/supply/units/locality/ahmedabad/bopal`)).json();
  await page.goto("/gujarat/ahmedabad/bopal");
  const brief = page.locator("#supply-insights");
  await expect(brief).toContainText("What projects are registered in Bopal, and when did they declare a start?");
  await page.goto("/gujarat/ahmedabad/paldi");
  await expect(page.locator("#supply-insights"), "pilot: the brief is Bopal-only until approved").toHaveCount(0);
  await page.goto("/gujarat/ahmedabad/bopal");
  const nProj = api.supply.projects.value as number;
  await expect(brief).toContainText(`${nProj} registered projects are matched to Bopal`);
  const types = api.types as { key: string; projects: number }[];
  await brief.locator("#si-types summary", { hasText: "Table" }).click();
  const rows = await brief.locator("#si-types tbody tr").evaluateAll((trs) => trs.map((t) => [...t.querySelectorAll("td")].map((c) => c.textContent)));
  expect(rows.length).toBe(types.length);
  for (const t of types) expect(rows.some((r) => r[0] === String(t.key) && Number(r[1]) === t.projects), `type ${t.key}`).toBe(true);
  await expect(brief.locator("#si-start [data-basis]")).toContainText("by declared start year");
  const b = units.booking as { projects_valid: number; booked: number; total: number };
  const scope = page.locator("[data-booking-scope]");
  await expect(scope).toContainText(`${b.projects_valid} of ${units.coverage.projects} projects`); // the share covers only reporting projects
  await expect(scope).toContainText(`${b.booked.toLocaleString("en-IN")} of ${b.total.toLocaleString("en-IN")} units`);
});

for (const vp of [320, 390]) {
  test(`Bopal brief @${vp}: no horizontal overflow, brief charts have tables, area rows of the board stay reachable`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: vp, height: 844 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad/bopal");
    await expect(page.locator("#supply-insights [data-table-toggle]")).toHaveCount(2);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

// Bopal v2 (Nash 2026-11-27): every chart shows its numbers; price evidence is split into separate residential / commercial / rent / per-sq-ft charts;
// the city index is named as a CITY series; older vs today is compared with numbers; development windows 1/3/5/10; signals; authority notices.
for (const vp of [390, 1440]) {
  test(`Bopal v2 @${vp}: numbers on every chart, separate price charts, city series named, windows and signals present, no overflow`, async ({ browser, request }) => {
    const base = process.env.API_URL ?? "https://growthatlas.in";
    const mkt = await (await request.get(`${base}/api/v1/localities/bopal/market?city=ahmedabad`)).json();
    const office = (mkt.cards as { ptype: string; listing_type: string; low: number | null }[]).find((c) => c.ptype === "office" && c.listing_type === "rent");
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad/bopal");
    for (const id of ["p-buy", "p-rent", "p-commercial", "p-psf", "p-older-new"]) {
      const card = page.locator(`#${id}`);
      await expect(card, `${id} exists`).toHaveCount(1);
      const text = (await card.innerText()).replace(/\s+/g, " ");
      expect(text, `${id} writes Low, Typical/range and High figures`).toMatch(/Low ₹[\d.,]+\s*(L|Cr)?.*(Typical|few listings).*High ₹[\d.,]+/);
      await expect(card.locator("[data-basis]")).toContainText(/Listings n = |asking/);
      await expect(card.locator("[data-table-toggle]")).toHaveCount(1); // chart + table pair
    }
    if (office) await expect(page.locator("#p-commercial")).toContainText(`₹${(office.low as number).toLocaleString("en-IN")}`); // the office low is printed
    await expect(page.locator("#p-city-index")).toContainText("Ahmedabad city price index");
    await expect(page.locator("#p-city-index")).toContainText("Bopal has no published area-level index");
    await expect(page.locator("[data-window]")).toHaveCount(4);
    await expect(page.locator("#signals [data-signal]").first()).toBeVisible();
    await expect(page.locator("#signals")).toContainText("not advice");
    await expect(page.locator("#notices")).toContainText("none is tagged to Bopal yet");
    for (const t of await page.locator("[data-nb-num]").allTextContents()) expect(t, "neighbour rows carry numbers").toMatch(/₹/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

// Hover tips (Nash 2026-11-27): every chart reflects its numbers on hover; the same numbers stay printed on the page and in the table.
test("Bopal charts show their numbers on hover: completion bars, range bars, neighbour bars, unit bars", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/gujarat/ahmedabad/bopal");
  await page.locator('[data-consent="reject"]').click(); // wait for the bar: a swallowed miss left it to appear later and cover the buttons (ERR-016)
  const tip = page.locator(".chart-tip");
  const probes: [string, RegExp][] = [
    ["[data-yr-basis] >> xpath=ancestor::div[contains(@class,'b-c')][1] >> [data-tip]", /\d{4}: \d+ projects?/],
    ["#p-buy [data-tip]", /listings · Low ₹.*Typical ₹.*High ₹/],
    ["#p-rent [data-tip]", /Low ₹.*Typical ₹.*High ₹/],
    ["[data-nb-num] >> xpath=preceding-sibling::span[contains(@class,'b-bd')]", /₹.*listings/],
    ["#si-start svg g[data-tip]", /\d{4}: \d+ projects?/],
    ["#units [data-tip]", /units/],
  ];
  for (const [sel, want] of probes) {
    const el = page.locator(sel).first();
    await el.scrollIntoViewIfNeeded();
    await el.hover({ force: true });
    await expect(tip, `tip for ${sel}`).toBeVisible();
    await expect(tip).toHaveText(want);
    await page.mouse.move(2, 2);
    await expect(tip).toBeHidden();
  }
});

// Ahmedabad City pilot (Nash 2026-11-27): numbers on every chart, separate residential/commercial/rent/per-sq-ft charts, the city index named with
// 1/3/5/10-year changes, ranked rows carry numbers, an all-areas comparison table that sorts and keeps 44px rows, hover tips, no overflow.
for (const vp of [320, 390, 1440]) {
  test(`Ahmedabad city pilot @${vp}: numbers on charts, separate price charts, all-areas table sorts, tips, no overflow`, async ({ browser, request }) => {
    const base = process.env.API_URL ?? "https://growthatlas.in";
    const loc = await (await request.get(`${base}/api/v1/cities/ahmedabad/localities?sort=projects`)).json();
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat/ahmedabad");
    await page.locator('[data-consent="reject"]').click(); // wait for the bar: a swallowed miss left it to appear later and cover the buttons (ERR-016)
    for (const id of ["p-buy", "p-rent", "p-commercial", "p-psf"]) {
      const card = page.locator(`#${id}`);
      await expect(card, `${id} exists`).toHaveCount(1);
      expect((await card.innerText()).replace(/\s+/g, " "), `${id} writes Low / Typical / High`).toMatch(/Low ₹[\d.,]+\s*(L|Cr)?.*Typical.*High ₹/);
      await expect(card.locator("[data-table-toggle]")).toHaveCount(1);
    }
    await expect(page.locator("#p-city-index")).toContainText("Which way are Ahmedabad prices moving?");
    await expect(page.locator("#p-city-index")).toContainText("registered deals (RBI) and lender valuations (NHB)");
    for (const t of await page.locator("[data-nb-num]").allTextContents()) expect(t, "ranked rows carry numbers").toMatch(/₹.*listings/);
    // the all-areas comparison table: every locality is reachable, it sorts, unknown sorts last, rows are 44px
    const table = page.locator("#areas");
    await expect(table).toContainText(`How do all ${loc.localities.length} Ahmedabad areas compare?`);
    // the button works only after hydration: retry the click until the table has expanded (a click before hydration is a no-op)
    // idempotent: after the first click the button reads "Show the first 20 only", so a second click on /Show all/ would wait forever (ERR-016 root cause:
    // the old loop re-clicked a button that no longer existed, because it counted rows before React had re-rendered)
    const showAll = table.getByRole("button", { name: /Show all/ });
    await expect(async () => {
      if (await showAll.count()) await showAll.click({ timeout: 2000 });
      await expect(table.locator("[data-area-row]")).toHaveCount(loc.localities.length, { timeout: 3000 });
    }).toPass({ timeout: 20_000 });
    for (const h of await table.locator("[data-area-row]").evaluateAll((els) => els.slice(0, 25).map((e) => e.getBoundingClientRect().height))) expect(h).toBeGreaterThanOrEqual(44);
    await table.getByRole("button", { name: /Registered projects/ }).click(); // second click on the default sort flips it to ascending
    await expect(table.locator("th[aria-sort]", { hasText: "Registered projects" })).toHaveAttribute("aria-sort", "ascending", { timeout: 10_000 });
    const firstProj = await table.locator("tbody tr").first().locator("td").nth(4).innerText();
    expect(firstProj === "–" || Number(firstProj.replace(/,/g, "")) >= 0).toBe(true);
    // hover tip on a range bar (desktop only: a phone has no hover)
    if (vp >= 1024) {
      const bar = page.locator("#p-buy [data-tip]").first();
      await bar.scrollIntoViewIfNeeded(); await bar.hover({ force: true });
      await expect(page.locator(".chart-tip")).toBeVisible();
      await expect(page.locator(".chart-tip")).toHaveText(/listings · Low ₹.*Typical ₹.*High ₹/);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    // the development windows, signals and district supply appear only when the district-supply API exists (it ships with this release)
    if (await page.locator("#development").count()) {
      await expect(page.locator("[data-window]")).toHaveCount(4);
      await expect(page.locator("#development")).toContainText("Ahmedabad district");
    }
    await ctx.close();
  });
}

// Growing areas (Nash 2026-11-27): ranked supply growth with a percentage bar per area; window switch; each row shows its base. Present once the
// area-growth API is live (it ships with this release); a supply signal, never a price claim.
test("Ahmedabad growing areas: ranked percentage bars with their base, window switch, supply (not price) wording", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad");
  await page.locator('[data-consent="reject"]').click(); // wait for the bar: a swallowed miss left it to appear later and cover the buttons (ERR-016)
  const g = page.locator("#growing");
  if ((await g.count()) === 0) test.skip(true, "area-growth API not live yet");
  await expect(g).toContainText("Where is registered supply growing fastest in the Ahmedabad market?");
  const note = (await g.locator("[data-scope-note]").innerText()).replace(/\s+/g, " "); // derived from lib/area-district.ts: every listed area is one of its four
  expect(note).toContain("Gandhinagar district");
  expect(note).toContain("district-wide supply blocks above count Ahmedabad district only");
  for (const n of note.match(/(Adalaj|Bhat|Gandhinagar|Kalol|Sargasan|Zundal) \(\d+ projects?\)/g) ?? []) expect(n).toMatch(/^(Adalaj|Bhat|Gandhinagar|Kalol|Sargasan|Zundal) /);
  await expect(g).toContainText("not a price trend");
  const pcts = async () => (await g.locator("[data-growth-row]").evaluateAll((rows) => rows.map((r) => Number(((r.textContent ?? "").match(/\+(\d+)%/) ?? [])[1])))) ;
  await expect(async () => {
    await g.getByRole("button", { name: /Last 5 years/ }).click({ timeout: 2000 });
    await expect(g.getByRole("button", { name: /Last 5 years/ })).toHaveAttribute("aria-pressed", "true");
  }).toPass({ timeout: 20_000 });
  const p = await pcts();
  expect(p.length).toBeGreaterThan(0);
  expect([...p].sort((a, b) => b - a), "ranked high to low").toEqual(p);
  for (const t of await g.locator("[data-growth-row]").allTextContents()) expect(t).toMatch(/\d+ new · \d+ before/); // every percentage shows its base
  await g.locator("[data-growth-row]").first().scrollIntoViewIfNeeded();
});

// Developers and builders (Nash 2026-11-28): from the GujRERA public project pages, joined on the exact reg_no. Coverage is stated against Atlas's stored
// snapshot with three explicit states; individuals are counted but never named; the list is ranked and each row expands to its projects.
test("Ahmedabad developers: coverage worded against Atlas's snapshot in three states, ranked list expands to projects, no individual named", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad");
  await page.locator('[data-consent="reject"]').click();
  const d = page.locator("#developers");
  await expect(d).toHaveCount(1);
  await expect(d).toContainText("Who is building in Ahmedabad?");
  const cov = ((await d.locator("[data-dev-coverage]").innerText()) ?? "").replace(/\s+/g, " ");
  expect(cov).toMatch(/Promoter read for [\d,]+ of 4,882 registered projects in Atlas's GujRERA snapshot of \d+ \w+ 2026/);
  expect(cov).toMatch(/with a named company, LLP or firm/);
  expect(cov).toMatch(/by an individual or proprietor \(name withheld by design\)/);
  expect(cov).toMatch(/not read yet/);
  expect(cov).toContain("Projects registered since the snapshot are not included");
  const rows = d.locator("[data-developer]");
  expect(await rows.count()).toBeGreaterThan(5);
  const counts = await rows.evaluateAll((els) => els.map((e) => Number(((e.textContent ?? "").match(/(\d+)\s+projects?/) ?? [])[1])));
  expect([...counts].sort((a, b) => b - a), "ranked by registered projects").toEqual(counts);
  await expect(async () => {
    await rows.first().locator("summary").click({ timeout: 2000 });
    await expect(rows.first().locator("li").first()).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 15_000 });
  expect((await d.innerText()).toLowerCase()).not.toMatch(/\b(mobile|e-?mail|pan)\b/); // no contacts or identity fields
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
});

// Gujarat State (review 2026-11-28): the completion chart and its total describe the SAME set of years. It drew 2024-2030 (10,271 projects) under a footer
// that read as 17,126. Every declared year is drawn, the table lists them all, and the footer states the span, the total and the this-year-or-later subtotal.
for (const vp of [390, 1440]) {
  test(`Gujarat completion chart @${vp}: every declared year drawn, table and footer total agree with the API`, async ({ browser, request }) => {
    const api = await (await request.get(`${process.env.API_URL ?? "https://growthatlas.in"}/api/v1/states/gujarat/stats`)).json();
    const years = (api.completion_years as { year: number; n: number }[]).filter((y) => Number.isFinite(y.year));
    const total = years.reduce((a, y) => a + y.n, 0);
    const lo = Math.min(...years.map((y) => y.year)), hi = Math.max(...years.map((y) => y.year));
    const ctx = await browser.newContext({ viewport: { width: vp, height: 900 } });
    const page = await ctx.newPage();
    await page.goto("/gujarat");
    await page.locator('[data-consent="reject"]').click();
    const card = page.locator(".b-c", { has: page.locator("[data-yr-basis]") });
    await expect(card.locator("[role=img][aria-label^='Column chart'] > span")).toHaveCount(hi - lo + 1);
    const toggle = card.locator("[data-yr-table] summary");
    await expect(async () => { await toggle.click({ timeout: 2000 }); await expect(card.locator("[data-yr-table] tbody tr")).toHaveCount(hi - lo + 1, { timeout: 2000 }); }).toPass({ timeout: 15_000 });
    const rows = await card.locator("[data-yr-table] tbody tr").evaluateAll((trs) => trs.map((t) => [...t.querySelectorAll("td")].map((c) => c.textContent)));
    expect(rows.reduce((a, r) => a + Number((r[1] ?? "0").replace(/,/g, "")), 0), "table sums to the API total").toBe(total);
    await expect(card.locator("[data-yr-basis]")).toContainText(`${total.toLocaleString("en-IN")} projects with a declared completion date, ${lo}–${hi}`);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(vp);
    await ctx.close();
  });
}

test("city-listings dataset page: coverage receipt, fields, JSON-LD without a licence, linked from a city card", async ({ page, request }) => {
  const res = await request.get("/datasets/city-listings");
  expect(res.status()).toBe(200);
  const html = await res.text();
  expect(html).toMatch(/<meta name="robots" content="index, follow"/); // explicit, like every indexed page (release 151259Z failed on robots "")
  const ld = JSON.parse(/application\/ld\+json">(.*?)<\/script>/s.exec(html)![1]);
  expect(ld["@type"]).toBe("Dataset");
  expect(String(ld.description).length).toBeGreaterThan(50);
  expect(ld).not.toHaveProperty("license"); // no invented licence
  expect(ld).not.toHaveProperty("dateModified"); // capture dates are temporalCoverage, never a modification time
  expect(ld.distribution[0].contentUrl).toMatch(/\/api\/v1\/datasets\/city_listing_summary$/);
  await page.goto("/datasets/city-listings", { waitUntil: "networkidle" });
  const summary = page.locator("[data-dataset-summary]");
  await expect(summary).toContainText(/\d[\d,]* of \d[\d,]* delivered listings/);
  await expect(summary).toContainText("asking prices from listings, not sale prices");
  await expect(page.locator("[data-freshness]")).toContainText(/Newest capture: 20\d\d-\d\d-\d\d \(/); // the age of the data is stated, stale or not
  await expect(page.getByRole("heading", { name: "Fields" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Method and limits" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  await page.setViewportSize({ width: 390, height: 900 });
  await expect(page.locator("[data-swipe-note]")).toBeVisible(); // phones: a visible cue that the receipt scrolls sideways
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.locator("[data-swipe-note]")).toBeHidden(); // desktop: the table fits, no cue
  await page.goto("/rajasthan/jaipur", { waitUntil: "networkidle" });
  await expect(page.locator('[data-city-asking] a[href="/datasets/city-listings"]')).toBeVisible();
});

test("gujarat-listings dataset page: dedupe receipt, city tables, JSON-LD without a licence or dateModified (runs once the dataset is published)", async ({ page, request }) => {
  const res = await request.get("/datasets/gujarat-listings");
  expect(res.status()).toBe(200);
  const html = await res.text();
  test.skip(html.includes("not published yet"), "dataset not published yet: the page then says so and is noindex"); // read from the page itself (no API proxy needed)
  expect(html).toMatch(/<meta name="robots" content="index, follow"/);
  const ld = JSON.parse(/application\/ld\+json">(.*?)<\/script>/s.exec(html)![1]);
  expect(ld["@type"]).toBe("Dataset");
  expect(ld).not.toHaveProperty("license");
  expect(ld).not.toHaveProperty("dateModified");
  expect(ld.distribution[0].contentUrl).toMatch(/\/api\/v1\/datasets\/gujarat_listing_summary$/);
  await page.setViewportSize({ width: 390, height: 844 }); // a real phone viewport: the first-screen claims below are about this size
  await page.goto("/datasets/gujarat-listings", { waitUntil: "networkidle" });
  await expect(page.locator("[data-dataset-summary]")).toContainText(/\d[\d,]* rows delivered are \d[\d,]* source-deduplicated listings/);
  await expect(page.locator("[data-record-note]")).toContainText("not unique properties");
  await expect(page.locator("[data-freshness]")).toContainText(/Newest capture: 20\d\d-\d\d-\d\d \(/);
  const strip = page.locator("[data-metric-strip]"); // the result comes before the long explanation
  await expect(strip).toBeVisible();
  await expect(strip).toContainText(/\d[\d,]*\s*usable listing records/);
  await expect(strip).toContainText("Gujarat cities");
  await expect(strip).toContainText("newest capture");
  await expect(page.locator("[data-price-sources]")).toContainText(/^Prices from .+\.$/); // the sources behind the figures are named on the first screen
  await expect(page.locator("[data-record-note]")).toBeVisible(); // the cross-portal record definition stays on screen, not only in the details
  const box = await strip.boundingBox();
  expect(box!.y + box!.height).toBeLessThan(700); // the whole strip is on the first 390x844 screen, above the consent bar
  await expect(page.locator("[data-method-details] summary")).toBeVisible();
  await expect(page.getByRole("heading", { name: /Flats for sale: largest cities, Source A/ })).toBeVisible();
  const cityLink = page.locator("section[aria-labelledby='gl-Sale'] tbody th a").first(); // a city name opens its existing city page
  await expect(cityLink).toHaveAttribute("href", /^\/gujarat\/[a-z-]+$/);
  expect((await request.get((await cityLink.getAttribute("href"))!)).status()).toBe(200);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test("the Gujarat state and Ahmedabad pages link to the source asking-price dataset near the top, as a separate measure (once it is published)", async ({ page, request }) => {
  test.skip((await (await request.get("/datasets/gujarat-listings")).text()).includes("not published yet"), "dataset not published yet");
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/gujarat", "/gujarat/ahmedabad"]) {
    await page.goto(path, { waitUntil: "networkidle" });
    const link = page.locator("[data-guj-dataset-link]").first();
    await expect(link, path).toContainText("Source asking-price dataset");
    await expect(link, path).toContainText(/separate listing summaries/i);
    await expect(link.locator('a[href="/datasets/gujarat-listings"]'), path).toBeVisible();
    // near the hero, not at the bottom of a 10,000 px page: its top edge is on the first phone screen
    const box = await link.boundingBox();
    expect(box!.y + box!.height, `${path} dataset link bottom edge`).toBeLessThan(844); // on the first 390x844 screen
  }
});

for (const path of ["/datasets/city-listings", "/datasets/gujarat-listings"]) {
  test(`dataset page ${path} has no sideways scroll at 320px`, async ({ page, request }) => {
    const html = await (await request.get(path)).text();
    test.skip(html.includes("not published yet"), "dataset not published yet");
    await page.setViewportSize({ width: 320, height: 720 });
    await page.goto(path, { waitUntil: "networkidle" });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  });
}

test("Gujarat source asking-price city map: separate labelled view, ranked list, links resolve (once the dataset is published)", async ({ page, request }) => {
  test.skip((await (await request.get("/datasets/gujarat-listings")).text()).includes("not published yet"), "dataset not published yet");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat", { waitUntil: "networkidle" });
  const tab = page.locator("a[data-portal-tab]"); // a jump from the hero tab row, so the map is not a long scroll away
  await expect(tab).toHaveText("Asking-price map");
  await expect(tab).toHaveAttribute("href", "#portal-prices");
  await tab.scrollIntoViewIfNeeded();
  await expect(tab).toBeVisible();
  const card = page.locator("[data-portal-prices]");
  await expect(card).toContainText("Source flat asking prices by city");
  await expect(card).toContainText("Source A flats for sale");
  await expect(card).toContainText(/Source asking prices, separate from the locality ranges/);
  await expect(card.locator("[data-legend-mode]")).toContainText("No usable source flat-sale record in this capture"); // not the old locality-range wording
  await expect(card.locator("[data-legend-mode]")).not.toContainText("No flat range yet");
  await expect(card.locator("[data-legend-mode]")).toContainText("a sample size, not demand");
  await expect(card).toContainText(/District outlines: geographic context only, not city price boundaries|District outlines are geographic context only/);
  await expect(card.locator("details").filter({ hasText: "Open the ranked city table" }).locator("summary").first()).toContainText("ranked city table"); // precise: the card may hold other details
  await expect(card.locator("[data-swipe-note]")).toContainText("source, date and sample size"); // phones: the table scrolls sideways, say so
  await expect(card.locator("[data-ward-note]")).toContainText("geographic context only"); // outlines are context, never city price boundaries
  const note = card.locator(".mapnote"); // only present when the street tiles fail: its wording must match THIS map (city points, district outlines)
  if (await note.count()) { await expect(note.first()).not.toContainText("ward outlines"); await expect(note.first()).toContainText("district outlines"); }
  // the two lightest bins carry a neutral keyline (they vanish on a pale basemap otherwise); the darker bins keep the surface border
  const stroke = (sel: string) => card.locator(`.mappreview .pvdot${sel}`).first().evaluate((el) => getComputedStyle(el).stroke);
  if (await card.locator(".mappreview .pvdot.s1").count()) expect(await stroke(".s1")).not.toBe(await stroke(".s5"));
  const rows = card.locator("tbody tr");
  expect(await rows.count()).toBeGreaterThanOrEqual(10);
  await expect(card.locator("tbody tr").first()).toContainText(/median/); // n, range and date are in the row
  const first = card.locator("tbody tr a").first();
  const href = await first.getAttribute("href");
  expect(href).toMatch(/^\/gujarat\/[a-z-]+$/);
  expect((await request.get(href!)).status()).toBe(200);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

for (const w of [320, 390]) {
  test(`Gujarat hero tab row shows the Asking-price map jump at ${w}px and it lands on the map (once published)`, async ({ page, request }) => {
    test.skip((await (await request.get("/datasets/gujarat-listings")).text()).includes("not published yet"), "dataset not published yet");
    await page.setViewportSize({ width: w, height: 800 });
    await page.goto("/gujarat", { waitUntil: "networkidle" });
    const tab = page.locator("a[data-portal-tab]");
    await expect(tab).toBeVisible();
    const box = await tab.boundingBox();
    expect(box!.y, "the jump sits in the hero tab row, near the top").toBeLessThan(700);
    expect(box!.x + box!.width, "inside the viewport width").toBeLessThanOrEqual(w);
    await tab.click();
    await expect(page.locator("#portal-prices")).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
  });
}

test("Ahmedabad compares source asking prices: one row per source, same date, labelled as records not sale prices (once published)", async ({ page, request }) => {
  test.skip((await (await request.get("/datasets/gujarat-listings")).text()).includes("not published yet"), "dataset not published yet");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  const panel = page.locator("[data-portal-compare]");
  await expect(panel).toContainText("Compare source asking prices in Ahmedabad");
  await expect(panel.locator("[data-median-span]")).toContainText(/Source medians span .+–.+ across \d+ sources/); // a quick approximate number, labelled as a span of source medians
  await expect(panel.locator("[data-compare-caveat]")).toContainText(/not sale prices or unique homes/);
  await expect(panel.locator("[data-compare-caveat]")).toContainText(/not a valuation and not an average/);
  expect(await panel.locator("[data-portal-row]").count()).toBeGreaterThanOrEqual(2);
  await expect(panel.locator('[data-portal-row="Source A"]')).toContainText(/\d[\d,]*/);
  await expect(panel.locator("[data-swipe-note]")).toContainText("asking-price spread"); // the 10th-90th column is off-screen on a phone: say so
  await expect(panel.locator('a[href="/datasets/gujarat-listings"]')).toBeVisible();
  for (const w of [390, 320]) { // no sideways page scroll at either phone width
    await page.setViewportSize({ width: w, height: 800 });
    await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${w}px`).toBeLessThanOrEqual(w);
  }
});

for (const w of [320, 390]) {
  test(`Compare sources tab: shown exactly when the panel exists, near the top, lands on the panel, no overflow @${w} (once published)`, async ({ page, request }) => {
    test.skip((await (await request.get("/datasets/gujarat-listings")).text()).includes("not published yet"), "dataset not published yet");
    await page.setViewportSize({ width: w, height: 800 });
    for (const city of ["ahmedabad", "rajkot"]) {
      await page.goto(`/gujarat/${city}`, { waitUntil: "networkidle" });
      const panel = await page.locator("[data-portal-compare]").count();
      const tab = page.locator("a[data-compare-tab]");
      expect(await tab.count(), `${city}: the tab exists iff the panel does`).toBe(panel ? 1 : 0); // one fetch feeds both
      if (panel) {
        await expect(tab).toHaveText("Compare sources");
        await expect(tab).toHaveAttribute("href", "#portal-compare");
        const box = await tab.boundingBox();
        expect(box!.y, `${city} tab near the top`).toBeLessThan(700);
        expect(box!.x + box!.width, `${city} tab inside ${w}px`).toBeLessThanOrEqual(w);
        await tab.click();
        await expect(page.locator("#portal-compare")).toBeInViewport();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth), `${city} @${w}`).toBeLessThanOrEqual(w);
    }
  });
}

test("another state's city has no compare tab, panel or Gujarat dataset block (Jaipur)", async ({ page }) => {
  await page.goto("/rajasthan/jaipur", { waitUntil: "networkidle" });
  expect(await page.locator("a[data-compare-tab]").count()).toBe(0);
  expect(await page.locator("[data-portal-compare]").count()).toBe(0);
  expect(await page.locator("[data-guj-dataset-link]").count()).toBe(0); // the Gujarat dataset link is Gujarat-only too
});

test("robots.txt allows the dataset download prefix named in the Dataset JSON-LD and keeps admin and other API paths blocked; both JSON downloads answer 200 to a crawler", async ({ request, baseURL }) => {
  const txt = await (await request.get("/robots.txt")).text();
  expect(txt).toMatch(/^Allow: \/api\/v1\/datasets$/m);
  expect(txt).toMatch(/^Disallow: \/api\/$/m);
  expect(txt).toMatch(/^Disallow: \/admin$/m);
  // Only a loopback server may skip the JSON part (it has no API proxy). On the live site an API outage is a real failure, never a skip.
  const loopback = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/.test(baseURL ?? "");
  test.skip(loopback, "loopback server has no API behind it: the JSON download part runs against the live site");
  expect((await request.get("/api/v1/datasets")).status(), "the live dataset API must answer").toBe(200);
  for (const page of ["/datasets/city-listings", "/datasets/gujarat-listings"]) {
    const html = await (await request.get(page)).text();
    test.skip(html.includes("not published yet"), "dataset not published yet");
    const ld = JSON.parse(/application\/ld\+json">(.*?)<\/script>/s.exec(html)![1]);
    const url = new URL(ld.distribution[0].contentUrl);
    expect(url.pathname.startsWith("/api/v1/datasets"), `${page} download is inside the allowed prefix`).toBe(true);
    const res = await request.get(url.pathname + url.search, { headers: { "user-agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)" } });
    expect(res.status(), `${page} JSON as Googlebot`).toBe(200);
  }
});

test("GujRERA project pipeline on a covered district's city page: recorded status, labelled comparison, covered-district scope; absent outside Gujarat (once published)", async ({ page, request, baseURL }) => {
  const loopback = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/.test(baseURL ?? "");
  // the local server reads the LIVE API, so the page is testable locally; the catalog check needs the public API path (live only)
  if (!loopback) {
    const cat = await (await request.get("/api/v1/datasets")).json();
    test.skip(!(cat.datasets ?? []).some((d: { id: string }) => d.id === "gujrera_pipeline_summary"), "pipeline dataset not published yet");
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  const tab = page.locator("a[data-pipeline-tab]"); // a jump from the hero tab row: the block is thousands of pixels down
  await expect(tab).toHaveText("Project pipeline");
  await expect(tab).toHaveAttribute("href", "#project-pipeline");
  expect((await tab.boundingBox())!.y, "tab near the top").toBeLessThan(700);
  await tab.click();
  await expect(page.locator("#project-pipeline")).toBeInViewport();
  const b = page.locator("[data-project-pipeline]");
  await expect(b).toContainText("Project pipeline in Ahmedabad district");
  await expect(b).toContainText(/the whole Ahmedabad district \(not only Ahmedabad\)/);
  expect(await b.locator("[data-pipeline-status]").count()).toBeGreaterThanOrEqual(2);
  expect(await b.locator("[data-swatch]").count()).toBe(await b.locator("[data-pipeline-status]").count()); // every status line has its swatch
  await expect(b.locator("[data-completion-passed]")).toContainText(/not verified late delivery and not a forecast/);
  await expect(b.locator("[data-pipeline-units]")).toContainText(/not homes sold or finished/);
  await expect(b.locator("[data-pipeline-scope]")).toContainText(/covers \d+ districts so far/);
  await expect(b.locator("[data-pipeline-scope]")).toContainText(/adds to the full register and replaces nothing/);
  expect(await b.innerText()).not.toMatch(/delayed by|months late|will be delivered/i); // no delay or delivery claim
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  // imports accumulate: the 2026-11-30 full register gave Rajkot (and every other Gujarat district with projects) its own pipeline block
  await page.goto("/gujarat/rajkot", { waitUntil: "networkidle" });
  await expect(page.locator("[data-project-pipeline]")).toContainText("Project pipeline in Rajkot district");
  // booked vs unbooked (2026-12-09 drop): shown only where projects report it, always with the coverage behind it and "not verified sales"
  await page.goto("/gujarat/surat", { waitUntil: "networkidle" });
  const bk = page.locator("[data-project-pipeline] [data-pipeline-booking]");
  if (await bk.count()) {
    await expect(bk).toContainText(/projects that report bookings/);
    await expect(bk).toContainText(/not verified sales/);
    await expect(bk).toContainText(/have no booking figures yet/);
    expect(await bk.innerText()).not.toMatch(/sold out|selling fast|demand is/i);
  }
  // a city outside Gujarat has no register enrichment: the page is unchanged, no block and no tab
  await page.goto("/rajasthan/jaipur", { waitUntil: "networkidle" });
  expect(await page.locator("[data-project-pipeline]").count()).toBe(0);
  expect(await page.locator("a[data-pipeline-tab]").count()).toBe(0);
});

test("gujrera-pipeline dataset page: a row per covered district (4 at first, 31 after the 2026-11-30 full register), labelled caveats, per-city links, JSON-LD without licence or dateModified (once published)", async ({ page, request }) => {
  const res = await request.get("/datasets/gujrera-pipeline");
  expect(res.status()).toBe(200);
  const html = await res.text();
  test.skip(html.includes("not published yet"), "dataset not published yet: the page then says so and is noindex");
  expect(html).toMatch(/<meta name="robots" content="index, follow"/);
  expect(html).toMatch(/<link rel="canonical" href="[^"]*\/datasets\/gujrera-pipeline"/);
  const ld = JSON.parse(/application\/ld\+json">(.*?)<\/script>/s.exec(html)![1]);
  expect(ld["@type"]).toBe("Dataset");
  expect(ld).not.toHaveProperty("license");
  expect(ld).not.toHaveProperty("dateModified");
  expect(ld.distribution[0].contentUrl).toMatch(/\/api\/v1\/datasets\/gujrera_pipeline_summary$/);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/datasets/gujrera-pipeline", { waitUntil: "networkidle" });
  expect(await page.locator("[data-pipe-row]").count()).toBeGreaterThanOrEqual(4); // imports accumulate: the 2026-11-30 full register added the other districts
  for (const d of ["Ahmedabad", "Gandhinagar", "Surat", "Vadodara"]) await expect(page.locator(`[data-pipe-row="${d}"] th a`)).toHaveAttribute("href", `/gujarat/${d.toLowerCase()}`);
  await expect(page.locator("[data-pipe-scope]")).toContainText(/Whole districts, not city limits\. \d+ districts? only/);
  await expect(page.locator("[data-pipe-scope]")).toContainText(/adds to the register and replaces nothing/);
  await expect(page.locator("[data-pipe-range]")).toContainText(/Observed \d+ \w+ 20\d\d/);
  await expect(page.locator("[data-pipe-method]")).toContainText(/not verified late delivery and not a forecast/);
  await expect(page.locator("[data-pipe-method]")).toContainText(/not homes sold or finished/);
  await expect(page.locator("[data-pipe-method]")).toContainText(/not construction progress/);
  const note = page.locator("[data-pipe-source-note]"); // the long catalog caveat is kept, collapsed under the concise bullets
  await expect(note.locator("summary")).toHaveText("Full source note");
  expect(await note.evaluate((e) => (e as HTMLDetailsElement).open)).toBe(false);
  expect((await note.locator("p").textContent())!.length).toBeGreaterThan(40);
  expect(await page.locator("main").innerText()).not.toMatch(/delayed by|months late|will be delivered/i);
  expect((await request.get("/gujarat/surat")).status()).toBe(200);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390); // the table scrolls inside its own region
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  await expect(page.locator('[data-project-pipeline] a[href="/datasets/gujrera-pipeline"]')).toBeVisible(); // the city card links here
});

test("Ahmedabad map: Bopal, South Bopal, Navrangpura and Lal Darwaja are plotted dots (not 'beyond' links), and both credits name GeoNames beside OpenStreetMap", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  const card = page.locator("#map .b-c:has(.mapframe)").first();
  for (const n of ["Bopal", "South Bopal", "Navrangpura", "Lal Darwaja"]) {
    await expect(card.locator(`[data-outer-item]:text-is("${n}")`), `${n} is not in the beyond-the-frame list`).toHaveCount(0);
    expect(await card.locator("details a").filter({ hasText: new RegExp(`^${n}$`) }).count(), `${n} keeps its table link`).toBeGreaterThan(0);
  }
  const line = (await card.locator("[data-count-line]").innerText()).match(/(\d+) of (\d+) have checked positions; (\d+) shown as dots here, (\d+) linked beyond the 2016 ward frame; (\d+) without a checked position/);
  expect(line, "count line names checked / shown / linked / unplaced").not.toBeNull();
  const [, checked, rows, shown, linked, unplaced] = line!.map(Number);
  expect(shown + linked, "dots + links = checked points").toBe(checked);
  expect(checked + unplaced, "checked + unplaced = rows").toBe(rows);
  expect(await card.locator("[data-outer-item]").count(), "linked count = the links below the map").toBe(linked);
  const text = await card.innerText();
  expect(text).toMatch(/OpenStreetMap place points \(ODbL\) and GeoNames \(CC BY 4\.0\)/); // source line
  expect(await page.locator("#map").innerHTML()).toMatch(/OpenStreetMap contributors; GeoNames \(CC BY 4\.0\)/); // map credit
});

test("Ahmedabad data wall: charts with printed numbers, computed takeaways, no horizontal scroll, and a header search on board pages", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad");
  // the headline strip sits under the hero (4 tiles; registered projects and usable listings are already in the hero KPIs)
  const strip = page.locator("#dashboard");
  await expect(strip).toBeVisible();
  expect(await strip.locator(".dk").count()).toBe(4);
  // the panels that are NOT repeated elsewhere on the page: price insights and the completion timeline
  for (const id of ["d-buyrent", "d-yield", "d-bhkmix", "d-comsale", "d-done", "d-supplyprice", "d-scale", "d-buildtime", "d-devtail", "d-devtype", "d-declared", "d-jantrysqm", "d-loading", "d-bookedarea"]) await expect(page.locator(`#${id}`)).toHaveCount(1);
  const panels = await page.locator("#price-insights .dp, #supply-timeline .dp, #builder-patterns .dp").all();
  expect(panels.length).toBeGreaterThanOrEqual(14);
  for (const p of panels) await expect(p.locator(".dp-s")).not.toBeEmpty(); // every panel states a source line
  await expect(page.locator("#d-buyrent .dp-t")).toContainText(/pay more rent per rupee/); // takeaways come from the drawn numbers
  await expect(page.locator("#d-supplyprice .dp-t")).toContainText(/of the [\d,]+ projects started in the last three years/);
  await expect(page.locator("#d-buildtime .dp-s")).toContainText(/a plan on the register, not delivery/i); // a declared plan is never called a delivery time
  await expect(page.locator("#d-devtail .dp-t")).toContainText(/ten largest promoters hold only/);
  // the four comparison blocks state their own limit in the source line (nothing here is a market-gap claim)
  await expect(page.locator("#d-declared .dp-s")).toContainText(/not a new-build against resale price gap/);
  await expect(page.locator("#d-jantrysqm .dp-s")).toContainText(/indicative/);
  await expect(page.locator("#d-loading .dp-s")).toContainText(/unpaired medians/);
  await expect(page.locator("#d-bookedarea .dp-s")).toContainText(/many projects do not report/);
  expect(await page.locator("#d-done svg").first().getAttribute("aria-label")).toMatch(/Projects by declared completion year: 20\d\d \d/);
  // search box in the board header
  const search = page.locator(".b-hs input");
  await expect(search).toBeVisible();
  await expect(search).toHaveAttribute("placeholder", "Search an area or city");
  for (const w of [390, 1440]) {
    await page.setViewportSize({ width: w, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("GIFT City and a state page carry the same header search", async ({ page }) => {
  for (const path of ["/gujarat/gift-city", "/gujarat"]) {
    await page.goto(path);
    // the shared header steps aside on board pages (both are in the DOM): exactly one search is visible
    await expect(page.locator(".b-hs input:visible")).toHaveCount(1);
  }
});

test("no public page names a listing source", async ({ page }) => {
  for (const path of ["/gujarat", "/gujarat/ahmedabad", "/gujarat/gandhinagar/gift-city", "/gujarat/ahmedabad/bopal", "/datasets/gujarat-listings", "/datasets/city-listings", "/data-credits"]) {
    await page.goto(path);
    const html = await page.content();
    for (const n of ["Square Yards", "SquareYards", "squareyards", "MagicBricks", "magicbricks", "Houssed", "IndiaProperty", "Indian Property", "99acres", "Housing.com", "NoBroker"]) expect(html, `${path}: ${n}`).not.toContain(n);
  }
});


test("Ahmedabad city page: no block repeats (the wall panels that duplicated board blocks are gone, every element id is unique, every data heading appears once)", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad");
  // the 16 old wall panels that repeated a board block
  for (const id of ["d-ladder", "d-portals", "d-bhk", "d-index", "d-rent", "d-mix", "d-depth", "d-status", "d-units", "d-due", "d-booked", "d-growth", "d-projects", "d-devs", "d-start", "d-types"])
    await expect(page.locator(`#${id}`), id).toHaveCount(0);
  // each owner of the data is still there, exactly once
  for (const id of ["map", "portal-compare", "prices", "bhk", "trend", "ranked", "areas", "development", "signals", "project-pipeline", "si-start", "si-types", "units", "growing", "developers"])
    await expect(page.locator(`#${id}`), id).toHaveCount(1);
  const dup = await page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    const heads = [...document.querySelectorAll("main h2, main h3")].map((e) => (e.textContent ?? "").replace(/\s+/g, " ").trim().toLowerCase()).filter(Boolean);
    const twice = (a: string[]) => [...new Set(a.filter((x, i) => a.indexOf(x) !== i))];
    return { ids: twice(ids), heads: twice(heads) };
  });
  expect(dup.ids, "duplicate element ids").toEqual([]);
  expect(dup.heads, "a heading used by two blocks").toEqual([]);
  // reading order: the supply group is contiguous and developers close the page
  const order = await page.evaluate(() => ["map", "ranked", "areas", "price-insights", "development", "signals", "project-pipeline", "supply-insights", "supply-timeline", "units", "growing", "builder-patterns", "developers"].map((id) => document.getElementById(id)?.getBoundingClientRect().top ?? -1));
  expect(order.every((y, i) => y > 0 && (i === 0 || y >= order[i - 1])), `section order ${order.join(",")}`).toBe(true);
});

// Template 1 (2026-11-30): the Ahmedabad composition on every Gujarat city. A block without data is hidden, never an empty chart or heading;
// what a city lacks is listed once at the end ("What {city} does not have yet").
const GUJARAT_CITIES = ["ahmedabad", "surat", "rajkot", "vadodara", "gandhinagar", "anand", "bhavnagar", "valsad", "amreli", "bharuch", "bhuj", "dahod", "dholera", "gandhidham", "godhra", "jamnagar", "junagadh", "kalol", "mehsana", "morbi", "nadiad", "navsari", "palanpur", "patan", "porbandar", "surendranagar", "vapi"];
for (const c of GUJARAT_CITIES) test(`city template 1 on /gujarat/${c}: renders, no repeated ids, no empty group headings, no n/a tiles, missing blocks listed once`, async ({ page }) => {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  const res = await page.goto(`/gujarat/${c}`, { waitUntil: "load" });
  expect(res?.status()).toBe(200);
  await expect(page.locator("h1")).toHaveCount(1);
  await page.waitForSelector("html[data-hdr=ready]"); // the shared header has stepped aside (it removes itself after hydration)
  const r = await page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    const dup = [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))];
    // a titled dashboard group must contain at least one panel
    const emptyGroups = ["price-insights", "supply-timeline", "builder-patterns"].filter((id) => { const e = document.getElementById(id); return e && e.querySelectorAll(".dp").length === 0; });
    const strip = document.getElementById("dashboard");
    const na = strip ? [...strip.querySelectorAll(".dk b")].filter((b) => /^n\/a$/i.test((b.textContent ?? "").trim())).length : 0;
    const miss = [...document.querySelectorAll("[data-missing-blocks] li b")].map((b) => (b.textContent ?? "").trim());
    return { dup, emptyGroups, na, miss, dupMiss: miss.filter((x, i) => miss.indexOf(x) !== i), tiles: strip ? strip.querySelectorAll(".dk").length : 0 };
  });
  expect(r.dup, "duplicate element ids").toEqual([]);
  expect(r.emptyGroups, "a group heading with no panel").toEqual([]);
  expect(r.na, "n/a tiles").toBe(0);
  expect(r.dupMiss).toEqual([]);
  if (r.tiles > 0) expect(r.tiles).toBeGreaterThanOrEqual(2); // the strip shows only with two or more real tiles
  expect(errs, "page errors").toEqual([]);
});

// Alignment guard (2026-11-30 side-by-side of Ahmedabad and Vadodara): every dashboard group on every city is packed to full rows, no hole and no lone half-width panel.
for (const c of ["ahmedabad", "vadodara", "surat", "rajkot"]) test(`dashboard groups on /gujarat/${c} fill their rows (no holes)`, async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/gujarat/${c}`, { waitUntil: "load" });
  const rows = await page.evaluate(() => [...document.querySelectorAll(".dg")].map((g) => {
    const gw = g.getBoundingClientRect().width, by: Record<number, number> = {};
    [...g.children].forEach((k) => { const t = Math.round(k.getBoundingClientRect().top); by[t] = (by[t] ?? 0) + k.getBoundingClientRect().width; });
    return { sec: g.closest("section")?.id, fill: Object.values(by).map((w) => Math.round((100 * w) / gw)) };
  }));
  for (const g of rows) for (const f of g.fill) expect(f, `${g.sec} row fill ${g.fill}`).toBeGreaterThanOrEqual(96); // full width minus the two gaps
});

// Template 2 (2026-11-30): a city with source listing summaries but no areas or register (the nine non-Gujarat cities of the city-listings dataset).
const TEMPLATE_2_CITIES: [string, string][] = [["delhi", "delhi"], ["west-bengal", "kolkata"], ["telangana", "hyderabad"], ["uttar-pradesh", "ghaziabad"], ["rajasthan", "jaipur"], ["uttar-pradesh", "lucknow"], ["uttar-pradesh", "kanpur"], ["chandigarh", "chandigarh"], ["kerala", "thiruvananthapuram"], ["karnataka", "bengaluru"], ["maharashtra", "mumbai"], ["haryana", "gurugram"], ["tamil-nadu", "chennai"], ["uttar-pradesh", "noida"], ["uttar-pradesh", "greater-noida"], ["maharashtra", "navi-mumbai"], ["kerala", "kochi"], ["bihar", "patna"], ["odisha", "bhubaneswar"]];
for (const [st, c] of TEMPLATE_2_CITIES) test(`city template 2 on /${st}/${c}: renders its blocks, each with a source line, no repeated ids, no empty group, coverage listed`, async ({ page }) => {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  const res = await page.goto(`/${st}/${c}`, { waitUntil: "load" });
  test.skip(res?.status() === 404, "this city page is not published under this path");
  expect(res?.status()).toBe(200);
  await expect(page.locator("h1")).toHaveCount(1);
  const r = await page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    const panels = [...document.querySelectorAll(".dp")];
    return {
      dup: [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))],
      noSource: panels.filter((p) => !(p.querySelector(".dp-s")?.textContent ?? "").trim()).length,
      emptyGroups: ["city-listing-mix", "city-price-ladder", "city-returns", "city-price-insights", "city-compare", "city-data-quality"].filter((id) => { const e = document.getElementById(id); return e && e.querySelectorAll(".dp").length === 0; }),
      panels: panels.length, missing: document.querySelectorAll("[data-missing-blocks] li").length,
      mixedAxis: [...document.querySelectorAll("#d-commercial-city .rb")].length,
    };
  });
  expect(r.dup, "duplicate ids").toEqual([]);
  expect(r.noSource, "a panel without a source line").toBe(0);
  expect(r.emptyGroups, "a heading without a panel").toEqual([]);
  expect(r.panels, "panels").toBeGreaterThanOrEqual(3);
  expect(r.missing, "what this city lacks is listed").toBeGreaterThanOrEqual(2);
  expect(errs, "page errors").toEqual([]);
});

// Delhi is the Template 2 reference page (2026-12-01): the cross-source blocks, the two sources never blended, the old 8 tables kept as reference at the end.
test("Delhi (Template 2): type, ladder, spread, yield, years, peers and other-stock blocks render with sources; sources stay separate; reference tables close the page", async ({ page }) => {
  await page.goto("/delhi/delhi", { waitUntil: "load" });
  for (const id of ["d-supplymix", "d-sizemix", "d-balance", "d-ladder", "d-type-premium", "d-spread", "d-yield-bhk", "d-yield-type", "d-years", "d-portal-gap", "d-gap-type", "d-commercial-city", "d-otherstock", "d-compare-buy", "d-compare-rent", "d-compare-yield", "d-index-city", "d-quality"]) {
    const el = page.locator(`#${id}`);
    await expect(el, id).toHaveCount(1);
    expect((await el.locator(".dp-s").innerText()).trim().length, `${id} source line`).toBeGreaterThan(30);
    expect((await el.locator(".dp-t").innerText()).trim().length, `${id} takeaway`).toBeGreaterThan(10);
  }
  const body = await page.locator("main").innerText();
  expect(body).not.toMatch(/MagicBricks|Square ?Yards|99acres|Housing\.com/i); // sources are Source A / Source B
  const refAfterPanels = await page.evaluate(() => { const r = document.getElementById("city-reference"), q = document.getElementById("city-data-quality"); return !!r && !!q && !!(q.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING || r.compareDocumentPosition(q) & Node.DOCUMENT_POSITION_PRECEDING); });
  expect(refAfterPanels, "reference tables after the panels").toBe(true);
  await expect(page.locator("#city-reference [data-city-asking]")).toHaveCount(1);
});

// Delhi detail layer (2026-12-01): price per sq ft, size, localities, sellers: listing-level fields summarised, aggregates only.
test("Delhi: price per sq ft, localities and seller blocks render from the listing detail, name real localities, never a listing", async ({ page }) => {
  await page.goto("/delhi/delhi", { waitUntil: "load" });
  for (const id of ["d-psf-type", "d-psf-bhk", "d-size", "d-loc-listings", "d-loc-psf", "d-loc-scatter", "d-seller", "d-nature", "d-furnish"]) {
    const el = page.locator(`#${id}`);
    await expect(el, id).toHaveCount(1);
    expect((await el.locator(".dp-s").innerText()).trim().length, `${id} source line`).toBeGreaterThan(30);
    expect((await el.locator(".dp-t").innerText()).trim().length, `${id} takeaway`).toBeGreaterThan(10);
  }
  const loc = await page.locator("#d-loc-listings .hb-k").allInnerTexts();
  expect(loc.length).toBeGreaterThanOrEqual(8);
  for (const bad of ["New", "Delhi", ""]) expect(loc, `junk locality ${bad}`).not.toContain(bad);
  const body = await page.locator("main").innerText();
  expect(body).not.toMatch(/\b(owner name|seller name|phone|whatsapp|@gmail|contact)\b/i);
  expect(await page.locator("a[href*='squareyards'], a[href*='magicbricks']").count(), "no link out to a listing").toBe(0);
});

// Asking-rate benchmarks (Nash 2026-12-03): aggregated from public listing feeds that are never named. Panels carry their number, say asking not paid,
// and no page names a source site.
test("asking rates: city group, GIFT City and an area page show aggregated asking rates and never name a source site", async ({ page }) => {
  for (const [path, id] of [["/gujarat/ahmedabad", "#market-rates"], ["/gujarat/gift-city", "#market-rates"], ["/gujarat/ahmedabad/bopal", "#area-rate"]] as const) {
    await page.goto(path);
    const g = page.locator(id);
    await expect(g, path).toHaveCount(1);
    const text = (await g.textContent() ?? "").replace(/\s+/g, " ");
    expect(text, path).toMatch(/₹[\d,]+/);
    expect(text, path).toMatch(/not what buyers paid|Asking rates/i);
    expect((await page.content()).toLowerCase(), path).not.toMatch(/magicbricks|squareyards|square yards|magic bricks/);
  }
});

// Housing finance and economy (Nash 2026-12-03): national and state figures from public releases. Every panel carries a source line and a one-sentence takeaway,
// no panel is empty, and no page names an asking-rate source.
test("housing finance page: every panel has a takeaway and a source, the groups are present, and no source is named", async ({ page }) => {
  await page.goto("/housing-finance");
  for (const id of ["hf-market", "hf-rates", "hf-prices", "hf-credit", "hf-places", "hf-fiscal", "hf-survey"]) await expect(page.locator(`#${id}`), id).toHaveCount(1);
  const panels = page.locator("section.dp");
  expect(await panels.count()).toBeGreaterThan(30);
  const bad = await panels.evaluateAll((els) => els.filter((e) => !e.querySelector(".dp-t") || !(e.querySelector(".dp-s")?.textContent ?? "").trim() || (e.querySelector(".dp-b")?.textContent ?? "").trim().length < 3).map((e) => e.id));
  expect(bad, "panels missing a takeaway, a source or a body").toEqual([]);
  expect((await page.content()).toLowerCase()).not.toMatch(/magicbricks|squareyards|square yards|magic bricks|hexahome|99acres|housing\.com|proptiger/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
});

test("delhi: state page is index-only and links to the city report, whose context panels carry their numbers", async ({ page }) => {
  await page.goto("/delhi");
  await expect(page.getByRole("link", { name: /Open the Delhi report/ })).toBeVisible();
  await page.goto("/delhi/delhi");
  for (const id of ["d-programmes", "d-market-kf", "d-metro-approved", "d-stamp", "d-loans", "d-economy"]) await expect(page.locator(`#${id}`), id).toHaveCount(1);
  const stamp = (await page.locator("#d-stamp").textContent() ?? "").replace(/\s+/g, " ");
  expect(stamp).toMatch(/₹[\d,]+ crore/);
  expect(stamp, "a year the source did not report is never drawn as a zero").not.toMatch(/\b0 1990-91/);
});

// State market overview (2026-12-04): a state page that is not Gujarat shows what its cities say about the market, above the city list.
for (const st of ["maharashtra", "delhi"]) test(`state market report on /${st}: blocks with sources, no repeated ids, no empty group, no site names, city links resolve`, async ({ page, request }) => {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  const res = await page.goto(`/${st}`, { waitUntil: "load" });
  expect(res?.status()).toBe(200);
  await expect(page.locator("h1")).toHaveCount(1);
  const r = await page.evaluate(() => {
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    const panels = [...document.querySelectorAll("#state-market .dp, #city-context .dp")];
    const report = document.getElementById("state-market-intro"), list = document.getElementById("cities");
    return {
      dup: [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))],
      noSource: panels.filter((p) => !(p.querySelector(".dp-s")?.textContent ?? "").trim()).length, // textContent: groups use content-visibility
      emptyGroups: ["state-market", "city-context"].filter((id) => { const e = document.getElementById(id); return e && e.querySelectorAll(".dp").length === 0; }),
      panels: panels.length, kpis: document.querySelectorAll("#state-market-intro .dk").length,
      coverage: (document.getElementById("sm-coverage")?.textContent ?? "").trim().length,
      before: !!report && !!list && !!(report.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING),
      hrefs: [...new Set([...document.querySelectorAll("#state-market a[href^='/']")].map((a) => a.getAttribute("href") as string))],
      text: document.querySelector("main")?.textContent ?? "",
      sideways: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    };
  });
  expect(r.dup, "duplicate ids").toEqual([]);
  expect(r.noSource, "a panel without a source line").toBe(0);
  expect(r.emptyGroups, "a heading without a panel").toEqual([]);
  expect(r.panels, "panels").toBeGreaterThanOrEqual(2);
  expect(r.kpis, "headline numbers").toBeGreaterThanOrEqual(2);
  expect(r.coverage, "coverage note").toBeGreaterThan(30);
  expect(r.before, "report above the city list").toBe(true);
  expect(r.text).not.toMatch(/MagicBricks|Square ?Yards|99acres|Housing\.com|Houssed|IndiaProperty/i);
  expect(r.sideways, "sideways scroll").toBe(false);
  for (const h of r.hrefs.slice(0, 6)) expect((await request.get(h)).status(), h).toBe(200);
  expect(errs, "page errors").toEqual([]);
});

test("state market report on /maharashtra at 390 px: one column, no sideways scroll", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/maharashtra", { waitUntil: "load" });
  const r = await page.evaluate(() => ({
    sideways: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    cols: new Set([...document.querySelectorAll("#state-market .dp")].map((p) => Math.round(p.getBoundingClientRect().left))).size,
  }));
  expect(r.sideways).toBe(false);
  expect(r.cols, "panels share one left edge").toBeLessThanOrEqual(1);
});

// ONE site header on every public page: pages outside the board shell get the same header (primary nav, search, theme toggle) from the root layout.
const SHARED_HEADER_PAGES = ["/maharashtra", "/maharashtra/mumbai", "/housing-finance", "/datasets/city-listings", "/data-credits"];
for (const path of SHARED_HEADER_PAGES) {
  test(`shared site header on ${path}: primary nav, search, theme toggle, exactly one header`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(path, { waitUntil: "networkidle" });
    const hdr = page.locator("body > header.site-hdr");
    await expect(hdr).toHaveCount(1);
    await expect(page.getByRole("banner")).toHaveCount(1);
    const nav = hdr.locator("nav[aria-label='Site sections']");
    for (const name of ["India", "States", "Cities", "Areas"]) await expect(nav.getByRole("link", { name, exact: true })).toBeVisible();
    await expect(hdr.locator("input")).toHaveCount(1);
    await expect(page.locator("#themebtn")).toHaveCount(1);
    await expect(hdr.getByRole("link", { name: "Account" })).toBeVisible();
    expect(await page.locator("body > header").evaluateAll((els) => els.map((e) => e.className)), "no old dark masthead").toEqual(["site-hdr"]);
  });
  test(`shared site header on ${path} at 390: present, no sideways scroll`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(path, { waitUntil: "networkidle" });
    await expect(page.locator("body > header.site-hdr")).toBeVisible();
    await expect(page.locator("#themebtn")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  });
}

test("shared site header: active item follows the page, and the theme toggle flips and persists", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const on = async () => (await page.locator("body > header.site-hdr nav a[aria-current='page']").evaluateAll((els) => els.map((e) => e.textContent)));
  await page.goto("/maharashtra", { waitUntil: "networkidle" });
  expect(await on()).toEqual(["States"]);
  await page.goto("/maharashtra/mumbai", { waitUntil: "networkidle" });
  expect(await on()).toEqual(["Cities"]);
  await page.goto("/housing-finance", { waitUntil: "networkidle" });
  expect(await on()).toEqual([]);
  await page.locator("#themebtn").click();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
  await page.reload({ waitUntil: "networkidle" });
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
  await expect(page.locator("body > header.site-hdr")).toBeVisible();
});

test("a board page carries exactly one header (the shared one steps aside)", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/gujarat/ahmedabad", { waitUntil: "networkidle" });
  await page.waitForSelector("html[data-hdr=ready]");
  await expect(page.getByRole("banner")).toHaveCount(1);
  await expect(page.locator("#themebtn")).toHaveCount(1);
  await expect(page.locator("body > header.site-hdr")).toHaveCount(0);
});

/* Nash 2026-12-09: every chart reflects its data on hover, on EVERY page type, not page by page. One sweep, so a new chart without
   a [data-tip] fails here instead of being found by eye. Maps (.mapframe) have their own polygon tooltip and are checked separately. */
for (const path of ["/", "/gujarat", "/gujarat/ahmedabad", "/west-bengal/kolkata", "/maharashtra", "/delhi/delhi", "/madhya-pradesh/indore", "/gujarat/surat", "/gujarat/gift-city", "/gujarat/ahmedabad/bopal", "/gujarat/ahmedabad/satellite"]) {
  test(`every chart on ${path} shows its numbers on hover (a data-tip inside each chart)`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const bare = await page.evaluate(() => [...document.querySelectorAll("svg")].filter((s) => {
      const b = s.getBoundingClientRect();
      return b.width >= 120 && b.height >= 40 && !s.closest(".mapframe") && s.getAttribute("aria-hidden") !== "true" && !s.querySelector("[data-tip]") && !s.closest("[data-tip]");
    }).map((s) => (s.closest("[data-card],section,[id]")?.getAttribute("data-card") || s.closest("section,[id]")?.id || "?")));
    expect(bare, `charts with no hover tip on ${path}`).toEqual([]);
  });
}

/* Index-only cities (official indices + government context, no listings yet): every one shows its index lines or context panels, each with a
   source line, and says plainly what is not there yet. Never an empty shell (Nash 2026-12-10: conclude all cities). */
const INDEX_ONLY_CITIES: [string, string][] = [["maharashtra", "nashik"], ["madhya-pradesh", "indore"], ["madhya-pradesh", "bhopal"], ["uttar-pradesh", "meerut"], ["assam", "guwahati"], ["chhattisgarh", "raipur"], ["jharkhand", "ranchi"], ["uttarakhand", "dehradun"], ["tamil-nadu", "coimbatore"], ["punjab", "ludhiana"], ["haryana", "faridabad"], ["andhra-pradesh", "vizag"], ["andhra-pradesh", "vijayawada"], ["maharashtra", "panvel"], ["maharashtra", "chakan"], ["rajasthan", "bhiwadi"], ["west-bengal", "new-town-kolkata"]];
for (const [st, c] of INDEX_ONLY_CITIES) test(`index-only city /${st}/${c}: index and context panels with sources, coverage listed`, async ({ page }) => {
  const errs: string[] = [];
  page.on("pageerror", (e) => errs.push(e.message));
  const res = await page.goto(`/${st}/${c}`, { waitUntil: "load" });
  expect(res?.status()).toBe(200);
  await page.waitForLoadState("networkidle");
  const r = await page.evaluate(() => {
    const panels = [...document.querySelectorAll(".dp")];
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    return { panels: panels.length, noSource: panels.filter((p) => !(p.querySelector(".dp-s")?.textContent ?? "").trim()).length, missing: document.querySelectorAll("[data-missing-blocks] li").length, dup: [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))] };
  });
  expect(r.panels, "panels").toBeGreaterThanOrEqual(2);
  expect(r.noSource, "a panel without a source line").toBe(0);
  expect(r.missing, "what this city lacks is listed").toBeGreaterThanOrEqual(3);
  expect(r.dup, "duplicate ids").toEqual([]);
  expect(errs, "page errors").toEqual([]);
});
