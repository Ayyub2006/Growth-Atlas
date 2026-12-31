import { expect, test, type Browser, type Page } from "@playwright/test";
import { CONSENT_SUMMARY } from "../../lib/consent-copy";

// Data-public privacy check (browser side only). It proves what the BROWSER does: no cookie or id before a choice, the
// request shape per consent state, Reject persistence, DNT/GPC handling, and that the consent copy matches the traffic.
// It does NOT verify database persistence (what the collector stores or deletes): that is analytics.spec.ts in the local
// stack (helpers/db), whose receipt is launch_check 7 and stays the full/commercial gate. A pass here is not a pass of 7.
const BOPAL = "/gujarat/ahmedabad/bopal";
type Sent = { path: string; body: Record<string, unknown> };

async function open(browser: Browser, extra: { headers?: Record<string, string>; init?: () => void } = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, extraHTTPHeaders: extra.headers });
  if (extra.init) await ctx.addInitScript(extra.init);
  const page = await ctx.newPage();
  const sent: Sent[] = [];
  const setCookies: string[] = [];
  page.on("request", (r) => {
    const p = new URL(r.url()).pathname;
    if (r.method() === "POST" && (p === "/api/v1/t" || p === "/api/v1/t/forget")) sent.push({ path: p, body: JSON.parse(r.postData() ?? "{}") });
  });
  page.on("response", (r) => { r.allHeaders().then((h) => { if (h["set-cookie"]) setCookies.push(r.url()); }, () => {}); });
  return { ctx, page, sent, setCookies };
}
const hide = (page: Page) => page.evaluate(() => {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
  document.dispatchEvent(new Event("visibilitychange"));
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
});
const vidOf = (page: Page) => page.evaluate(() => { const t = localStorage.getItem("ra-vid"); return t === null ? null : (JSON.parse(t) as { id: string }).id; });
const flushed = async (page: Page, sent: Sent[], n = 1) => { await hide(page); await expect.poll(() => sent.length, { timeout: 8000 }).toBeGreaterThanOrEqual(n); };

test("before any choice: no cookie, no id, and requests carry no id or granted consent", async ({ browser }) => {
  const { ctx, page, sent, setCookies } = await open(browser);
  await page.goto(BOPAL, { waitUntil: "load" });
  await expect(page.locator("#consent")).toBeVisible();
  await flushed(page, sent);
  for (const s of sent) { expect(s.body.consent).not.toBe("granted"); expect(s.body).not.toHaveProperty("vid"); }
  expect(await vidOf(page)).toBeNull();
  expect(setCookies, "no response set a cookie").toEqual([]);
  expect(await ctx.cookies()).toEqual([]);
  await ctx.close();
});

test("Accept makes a browser-storage id (never a cookie) and sends it with granted consent", async ({ browser }) => {
  const { ctx, page, sent, setCookies } = await open(browser);
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.locator('[data-consent="accept"]').click();
  await expect.poll(() => vidOf(page)).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
  const vid = await vidOf(page);
  await page.reload({ waitUntil: "load" });
  await flushed(page, sent);
  expect(sent.some((s) => s.path === "/api/v1/t" && s.body.consent === "granted" && s.body.vid === vid)).toBe(true);
  expect(setCookies).toEqual([]);
  expect(await ctx.cookies()).toEqual([]);
  await ctx.close();
});

test("every board page offers Privacy choices, and Reject after Accept forgets the id and persists", async ({ browser }) => {
  const { ctx, page, sent } = await open(browser);
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.locator('[data-consent="accept"]').click();
  const vid = await expect.poll(() => vidOf(page)).not.toBeNull().then(() => vidOf(page));
  const reopen = page.locator("[data-consent-open]").first();
  await expect(reopen, "a visible Privacy choices control on a board page").toBeVisible();
  await reopen.click();
  await page.locator('[data-consent="reject"]').click();
  await expect.poll(() => vidOf(page)).toBeNull();
  await expect.poll(() => sent.some((s) => s.path === "/api/v1/t/forget" && s.body.vid === vid)).toBe(true);
  await page.reload({ waitUntil: "load" });
  await expect(page.locator("#consent")).toBeHidden();
  const before = sent.length;
  await flushed(page, sent, before + 1);
  for (const s of sent.slice(before)) { expect(s.body).not.toHaveProperty("vid"); expect(s.body.consent).not.toBe("granted"); }
  await ctx.close();
});

test("DNT and GPC: no id is made even after Accept, and no request carries one", async ({ browser }) => {
  for (const extra of [{ headers: { DNT: "1" }, init: () => Object.defineProperty(navigator, "doNotTrack", { value: "1" }) },
    { init: () => Object.defineProperty(navigator, "globalPrivacyControl", { value: true }) }]) {
    const { ctx, page, sent } = await open(browser, extra);
    await page.goto(BOPAL, { waitUntil: "load" });
    if (await page.locator('[data-consent="accept"]').isVisible()) await page.locator('[data-consent="accept"]').click();
    await page.waitForTimeout(300);
    await flushed(page, sent);
    expect(await vidOf(page)).toBeNull();
    for (const s of sent) expect(s.body).not.toHaveProperty("vid");
    await ctx.close();
  }
});

test("the consent copy matches the traffic: the bar says what the copy file says and the wire carries only covered fields", async ({ browser }) => {
  const { ctx, page, sent } = await open(browser);
  await page.goto(`${BOPAL}?utm_source=zqtest`, { waitUntil: "load" });
  expect((await page.locator("#consent .consent-text").innerText()).replace(/\s+/g, " ")).toContain(CONSENT_SUMMARY);
  await flushed(page, sent);
  const BATCH = new Set(["v", "consent", "vid", "ref", "utm", "events"]);
  const EVENT = new Set(["type", "path", "area", "project", "q", "n", "ms", "pct", "name", "value", "props"]);
  for (const s of sent.filter((x) => x.path === "/api/v1/t")) {
    for (const k of Object.keys(s.body)) expect(BATCH.has(k), `batch field ${k}`).toBe(true);
    for (const e of s.body.events as Record<string, unknown>[]) for (const k of Object.keys(e)) expect(EVENT.has(k), `event field ${k}`).toBe(true);
  }
  await ctx.close();
});
