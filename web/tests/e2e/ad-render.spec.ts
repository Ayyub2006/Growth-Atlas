import { expect, test, type Page, type Route } from "@playwright/test";

// Sponsored rendering (Plan 3 A7). The API is mocked, so these tests pin the FRONT END contract whatever the backend serves:
// fixed boxes (no layout shift), labels, rel, RERA, one view beacon per hold after a hold renewal, Save-Data, kill, stale routes.
const SLOTS = ["strip", "feature", "band", "card1", "card2"] as const;
const WEBP = Buffer.from("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==", "base64");
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");
const SHA = "a".repeat(64);
const BOPAL = "/gujarat/ahmedabad/bopal", SHELA = "/gujarat/ahmedabad/shela";
const hex = (n: number, c: string) => c.repeat(n);

type Fmt = "text" | "image_text";
const ad = (slot: (typeof SLOTS)[number], placement: number, fmt: Fmt, name = "Acme") => ({
  slot, kind: "sponsored", ad_kind: "project", ad_id: placement, placement_id: placement, advertiser: `${name} Homes`, headline: `${name} three-bedroom homes ready to move in (${slot})`,
  body: "Gated community near the ring road with a clubhouse.", image_url: fmt === "image_text" ? `/ad-assets/${SHA}.webp` : null, cta_url: `https://example.com/${name}/${slot}`,
  rera_project_no: `PR/GJ/AHMEDABAD/AHMEDABAD CITY/${placement}`, rera_agent_no: null, rera_qr_asset: `/ad-assets/${SHA}.png`, creative_format: fmt,
  issued_at: 1700000040, hold_id: hex(32, "a"), view_token: hex(64, "b"),
});
const feed = (fmt: Fmt, name = "Acme", base = 10) => ({ page: "x", slots: SLOTS.map((s, i) => ad(s, base + i, fmt, name)) });

type Beacon = { event: string; slot: string; page: string; placement_id: number; hold_id: string; view_token: string; visible_ms: number; visible_ratio: number };
type Rig = { events: Beacon[]; renews: { slot: string; hold_id: string }[]; feedCalls: string[] };

/** Routes the three ad endpoints. `feedFor(path)` may return a delay and a body; `renew` answers hold renewals. */
async function rig(page: Page, opts: { feedFor?: (path: string) => { body: unknown; delayMs?: number }; renew?: (n: number, slot: string) => unknown } = {}): Promise<Rig> {
  const r: Rig = { events: [], renews: [], feedCalls: [] };
  await page.route("**/ad-assets/*", (rt) => rt.fulfill({ status: 200, contentType: rt.request().url().endsWith(".png") ? "image/png" : "image/webp", body: rt.request().url().endsWith(".png") ? PNG : WEBP }));
  await page.route("**/api/v1/pages/**/ads*", async (rt: Route) => {
    const path = new URL(rt.request().url()).pathname.replace("/api/v1/pages/", "").replace(/\/ads$/, "");
    r.feedCalls.push(path);
    const { body, delayMs } = opts.feedFor?.(path) ?? { body: feed("text") };
    if (delayMs) await new Promise((ok) => setTimeout(ok, delayMs));
    try { await rt.fulfill({ status: 200, contentType: "application/json", headers: { "cache-control": "no-store" }, body: JSON.stringify(body) }); } catch { /* the request was aborted: the page left the route */ }
  });
  await page.route("**/api/v1/ads/hold/renew", async (rt) => {
    const sent = JSON.parse(rt.request().postData() ?? "{}");
    r.renews.push({ slot: sent.slot, hold_id: sent.hold_id });
    const n = r.renews.length;
    await rt.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(opts.renew?.(n, sent.slot) ?? { status: "renewed", hold_id: hex(32, String(n % 10)), issued_at: 1700000200 + n, view_token: hex(64, "c"), expires_in_s: 120 }) });
  });
  await page.route("**/api/v1/ads/events", async (rt) => { r.events.push(JSON.parse(rt.request().postData() ?? "{}")); await rt.fulfill({ status: 202, contentType: "application/json", body: '{"counted":true}' }); });
  return r;
}

const clsInit = () => {
  const w = window as unknown as { __cls: number; __clsSrc: unknown[] };
  w.__cls = 0;
  w.__clsSrc = [];
  type Shift = { value: number; hadRecentInput: boolean; startTime: number; sources?: { node?: Node; previousRect: DOMRect; currentRect: DOMRect }[] };
  const name = (n?: Node) => { const e = n as Element | undefined; return e && e.tagName ? `${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}${typeof e.className === "string" && e.className ? "." + e.className.split(" ").join(".") : ""}` : "#text"; };
  new PerformanceObserver((l) => {
    for (const e of l.getEntries() as unknown as Shift[]) {
      if (e.hadRecentInput) continue;
      w.__cls += e.value;
      // which elements moved, from where to where: a failing CLS gate must name its cause
      w.__clsSrc.push({ v: +e.value.toFixed(4), t: Math.round(e.startTime), moved: (e.sources ?? []).map((s) => `${name(s.node)} y${Math.round(s.previousRect.y)}>${Math.round(s.currentRect.y)} h${Math.round(s.previousRect.height)}>${Math.round(s.currentRect.height)}`) });
    }
  }).observe({ type: "layout-shift", buffered: true });
};
const cls = (p: Page) => p.evaluate(() => (window as unknown as { __cls: number }).__cls);
const boxes = (p: Page) => p.$$eval(".slot", (els) => els.map((e) => { const b = e.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; }));
const shown = (p: Page) => p.locator("[data-ad-slot]");

for (const width of [360, 1440]) {
  for (const fmt of ["text", "image_text"] as const) {
    test(`${fmt} sponsored creatives fill every slot in its fixed box, labelled, with RERA and no layout shift at ${width}px`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width, height: 900 } });
      const page = await ctx.newPage();
      await page.addInitScript(clsInit);
      const pageErrors: string[] = [];
      page.on("pageerror", (e) => pageErrors.push((e.stack ?? String(e)).slice(0, 400)));
      const r = await rig(page, { feedFor: () => ({ body: feed(fmt), delayMs: 700 }) });
      await page.goto(BOPAL, { waitUntil: "load" });
      await expect(page.locator(".house")).toHaveCount(5);
      const before = await boxes(page);
      await expect(shown(page)).toHaveCount(5, { timeout: 15_000 });
      expect(await boxes(page), "the swap from house tile to creative keeps every box the same size").toEqual(before);
      for (const slot of SLOTS) {
        const el = page.locator(`[data-ad-slot="${slot}"]`);
        await el.scrollIntoViewIfNeeded();
        await expect(el.getByText("Sponsored", { exact: true })).toBeVisible();
        await expect(el.getByText("Acme Homes")).toBeVisible();
        await expect(el.getByRole("heading")).toBeVisible();
        await expect(el.getByText(/RERA PR\/GJ\/AHMEDABAD/).first()).toBeAttached();
        const cta = el.getByRole("link").filter({ hasText: "Learn more" });
        expect(await cta.getAttribute("rel")).toBe("sponsored nofollow noopener");
        await expect(el).toHaveAttribute("data-format", fmt);
        expect(await el.locator("article").evaluate((a) => a.scrollHeight - a.clientHeight), `${slot} overflow`).toBeLessThanOrEqual(1);
      }
      await expect(page.locator('[data-ad-slot="feature"] img.sp-qr')).toBeVisible(); // the roomy slot draws the register QR
      expect(await page.locator("a.sp-qrlink").count(), "compact slots link the QR").toBeGreaterThan(0);
      // a failing gate must name what moved and whether React recovered from a hydration error (a recovery re-renders the page)
      const moved = await page.evaluate(() => JSON.stringify((window as unknown as { __clsSrc: unknown[] }).__clsSrc));
      expect(await cls(page), `CLS; layout shifts: ${moved}; page errors: ${JSON.stringify(pageErrors)}`).toBeLessThan(0.005);
      expect(r.feedCalls).toEqual(["gujarat/ahmedabad/bopal"]);
      await ctx.close();
    });
  }
}

test("Save-Data prefers the text layout even for an image creative", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 900 } });
  const page = await ctx.newPage();
  await page.addInitScript(() => Object.defineProperty(navigator, "connection", { value: { saveData: true }, configurable: true }));
  await rig(page, { feedFor: () => ({ body: feed("image_text") }) });
  await page.goto(BOPAL);
  await expect(shown(page)).toHaveCount(5);
  for (let i = 0; i < 5; i++) await expect(shown(page).nth(i)).toHaveAttribute("data-format", "text");
  expect(await page.locator(".sp-media").count()).toBe(0);
  await ctx.close();
});

test("an empty or failed ad answer leaves the five house tiles and breaks nothing", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 900 } });
  const page = await ctx.newPage();
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/api/v1/pages/**/ads*", (rt) => rt.fulfill({ status: 500, body: "boom" }));
  await page.goto(BOPAL);
  await page.waitForTimeout(1200);
  await expect(page.locator(".house")).toHaveCount(5);
  expect(errors).toEqual([]);
  await ctx.close();
});

test("a below-the-fold ad is renewed on approach, after a 3-minute wait, BEFORE exactly one view beacon that carries the renewed token", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 700 } });
  const page = await ctx.newPage();
  await page.clock.install();
  const r = await rig(page, { feedFor: () => ({ body: feed("text") }) });
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.clock.fastForward("00:02"); // lets the idle callback fetch the feed
  await expect(shown(page)).toHaveCount(5);
  await page.clock.fastForward("03:00"); // the reader lingers three minutes before scrolling
  const band = page.locator('[data-ad-slot="band"]');
  expect(r.renews.filter((x) => x.slot === "band"), "no renewal before the slot approaches").toHaveLength(0);
  await band.scrollIntoViewIfNeeded();
  await page.clock.runFor(1500);
  await expect.poll(() => r.events.filter((e) => e.slot === "band").length).toBe(1);
  const beacon = r.events.find((e) => e.slot === "band")!;
  expect(r.renews.some((x) => x.slot === "band")).toBe(true);
  expect(beacon.event).toBe("impression");
  expect(beacon.visible_ms).toBe(1000);
  expect(beacon.visible_ratio).toBeGreaterThanOrEqual(0.5);
  expect(beacon.page).toBe("gujarat/ahmedabad/bopal");
  expect(beacon.hold_id, "the beacon uses the renewed hold, not the one from page load").not.toBe(hex(32, "a"));
  expect(beacon.view_token).toBe(hex(64, "c"));
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.clock.runFor(2000);
  await band.scrollIntoViewIfNeeded();
  await page.clock.runFor(2500);
  expect(r.events.filter((e) => e.slot === "band"), "one beacon per view").toHaveLength(1);
  await ctx.close();
});

test("a killed renewal swaps the creative for the house tile at the same size and never beacons", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.addInitScript(clsInit);
  const r = await rig(page, { feedFor: () => ({ body: feed("image_text"), delayMs: 700 }), renew: (_n, slot) => (slot === "feature" ? { status: "killed" } : undefined) });
  await page.goto(BOPAL, { waitUntil: "load" });
  await expect(page.locator(".house")).toHaveCount(5);
  const sized = await boxes(page); // the reserved boxes before any creative arrives
  await expect(page.locator('[data-ad-slot="band"]')).toBeVisible(); // the others are served
  await expect(page.locator('[data-slot="feature"] .house')).toBeVisible(); // the killed one is back to the house tile
  await expect(page.locator('[data-ad-slot="feature"]')).toHaveCount(0);
  expect(await boxes(page), "every box, including the killed one, keeps its size").toEqual(sized);
  await page.locator('[data-slot="feature"]').scrollIntoViewIfNeeded();
  await page.waitForTimeout(1600);
  expect(r.events.filter((e) => e.slot === "feature")).toEqual([]);
  expect(await cls(page)).toBeLessThan(0.005);
  await ctx.close();
});

test("an unavailable renewal keeps the creative on screen and sends no beacon", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const r = await rig(page, { feedFor: () => ({ body: feed("text") }), renew: () => ({ status: "unavailable" }) });
  await page.goto(BOPAL);
  await expect(shown(page)).toHaveCount(5);
  await page.locator('[data-ad-slot="feature"]').scrollIntoViewIfNeeded();
  await page.waitForTimeout(2000);
  expect(r.renews.length).toBeGreaterThan(0);
  await expect(page.locator('[data-ad-slot="feature"]')).toBeVisible();
  expect(r.events).toEqual([]);
  await ctx.close();
});

test("a tab hidden mid-second restarts a FRESH second when it returns, with no scroll and exactly one beacon", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  // The tab starts hidden, so no slot can have been counting its second while the page loaded, whatever the layout puts above
  // the fold (at 1440 px the feature slot is on the first screen). The second only starts when the test shows the tab.
  await page.addInitScript(() => { Object.defineProperty(document, "visibilityState", { get: () => (window as unknown as { __vis?: string }).__vis ?? "hidden", configurable: true }); });
  const r = await rig(page, { feedFor: () => ({ body: feed("text") }) });
  await page.goto(BOPAL);
  await expect(shown(page)).toHaveCount(5);
  const setVis = (v: string) => page.evaluate((x) => { (window as unknown as { __vis: string }).__vis = x; document.dispatchEvent(new Event("visibilitychange")); }, v);
  await page.locator('[data-ad-slot="feature"]').scrollIntoViewIfNeeded();
  expect(r.events.filter((e) => e.slot === "feature"), "a hidden tab counts nothing").toEqual([]);
  await setVis("visible");
  await page.waitForTimeout(500);
  await setVis("hidden");
  await page.waitForTimeout(1300); // longer than the original second: a timer that survived the hide would have fired
  expect(r.events.filter((e) => e.slot === "feature")).toEqual([]);
  await setVis("visible");
  await page.waitForTimeout(600);
  expect(r.events.filter((e) => e.slot === "feature"), "not before a new full second").toEqual([]);
  await expect.poll(() => r.events.filter((e) => e.slot === "feature").length, { timeout: 3000 }).toBe(1);
  await page.waitForTimeout(1500);
  expect(r.events.filter((e) => e.slot === "feature")).toHaveLength(1);
  await ctx.close();
});

test("client-side A to B to A: each visit fetches once, only that route renders and beacons, a stale A answer cannot overwrite B", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.addInitScript(clsInit);
  let aVisits = 0;
  const r = await rig(page, {
    feedFor: (path) => {
      if (path.endsWith("bopal")) { aVisits++; return aVisits === 1 ? { body: feed("text", "Alpha", 10), delayMs: 2500 } : { body: feed("text", "Alpha", 10) }; }
      return { body: feed("image_text", "Beta", 20) };
    },
  });
  await page.goto(BOPAL, { waitUntil: "load" });
  await expect(page.locator(".house")).toHaveCount(5); // A's first answer is still in flight
  await page.evaluate(() => { (window as unknown as { __marker: number }).__marker = 1; }); // survives a client-side navigation, not a reload
  await page.locator(`main a[href="${SHELA}"]`).first().click(); // the real "nearby" link
  await expect(page).toHaveURL(new RegExp(`${SHELA}$`));
  expect(await page.evaluate(() => (window as unknown as { __marker?: number }).__marker), "client-side navigation, not a reload").toBe(1);
  await expect(shown(page)).toHaveCount(5);
  await expect(page.getByText("Beta Homes").first()).toBeVisible();
  const boxesB = await boxes(page);
  await page.waitForTimeout(3000); // A's delayed answer arrives now and must be ignored
  await expect(page.getByText("Alpha Homes")).toHaveCount(0);
  await expect(page.getByText("Beta Homes").first()).toBeVisible();
  await page.locator('[data-ad-slot="feature"]').scrollIntoViewIfNeeded();
  await expect.poll(() => r.events.filter((e) => e.slot === "feature").length, { timeout: 4000 }).toBe(1);
  expect(r.events.find((e) => e.slot === "feature")).toMatchObject({ page: "gujarat/ahmedabad/shela", placement_id: 21 });
  await page.locator(`main a[href="${BOPAL}"]`).first().click();
  await expect(page).toHaveURL(new RegExp(`${BOPAL}$`));
  expect(await page.evaluate(() => (window as unknown as { __marker?: number }).__marker), "still no reload").toBe(1);
  await expect(page.getByText("Alpha Homes").first()).toBeVisible();
  await expect(page.getByText("Beta Homes")).toHaveCount(0);
  await page.locator('[data-ad-slot="feature"]').scrollIntoViewIfNeeded();
  await expect.poll(() => r.events.filter((e) => e.page === "gujarat/ahmedabad/bopal" && e.slot === "feature").length, { timeout: 4000 }).toBe(1);
  expect(r.events.find((e) => e.page === "gujarat/ahmedabad/bopal" && e.slot === "feature")).toMatchObject({ placement_id: 11 });
  expect(r.feedCalls.filter((p) => p.endsWith("bopal")), "A: one fetch per visit").toHaveLength(2);
  expect(r.feedCalls.filter((p) => p.endsWith("shela")), "B: one fetch").toHaveLength(1);
  expect(boxesB.length).toBe(5);
  const sources = await page.evaluate(() => JSON.stringify((window as unknown as { __clsSrc: unknown[] }).__clsSrc));
  expect(await cls(page), `layout shifts: ${sources}`).toBeLessThan(0.01);
  await ctx.close();
});
