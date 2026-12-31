import { createHash } from "crypto";
import { expect, test, type Browser, type BrowserContext, type Page } from "@playwright/test";
import { CONSENT_SUMMARY, DNT_COPY, NO_CONSENT_STORED, TECHNICAL_COLUMNS } from "../../lib/consent-copy";
import { rows, sql, until } from "./helpers/db";
import { writeReceipt, type CaseStatus } from "./helpers/receipt";

// Launch check 7 (deploy/launch_check.sh): the browser emitter really delivers what the consent bar and privacy page say, nothing more.
// Each case drives a real browser against the preview and then READS THE DATABASE; a collector that answered 204 and stored nothing
// fails here. The receipt perf/analytics-e2e.json is written from whatever ran: a case that did not run leaves it incomplete.
const CASES = [
  "page_view_reaches_event_table", "search_reaches_event_table", "no_cookie_before_choice", "accept_sets_consent_id",
  "reject_deletes_id_and_events", "dnt_and_gpc_store_hourly_count_only", "copy_matches_browser_traffic",
] as const;
const EXTRA = ["withdrawn_id_is_never_reused", "pre_choice_page_view_not_linked_to_id", "reordered_beacon_after_forget_stores_nothing"] as const; // not required by launch check 7, recorded in the receipt beside the seven
const results = new Map<string, CaseStatus>();
test.describe.configure({ mode: "serial" });
test.afterAll(() => writeReceipt("perf/analytics-e2e.json", [...CASES, ...EXTRA], results));

// A plain desktop user agent: the collector flags headless and crawler agents as bots and does not count them.
const UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36";
const BOPAL = "/gujarat/ahmedabad/bopal";
const tag = () => "zq" + Array.from({ length: 10 }, () => String.fromCharCode(97 + Math.floor(Math.random() * 26))).join("");
const vidHash = (vid: string) => createHash("sha256").update(`vid|${vid}`).digest("hex");
const visitorRows = (hash: string) => rows<{ n: number }>(`select count(*)::int as n from analytics.event where visitor_hash = decode('${hash}', 'hex')`)[0].n;

type Sent = { path: string; body: Record<string, unknown> };
async function open(browser: Browser, extra: { headers?: Record<string, string>; init?: () => void } = {}) {
  const ctx = await browser.newContext({ userAgent: UA, viewport: { width: 1280, height: 800 }, extraHTTPHeaders: extra.headers });
  if (extra.init) await ctx.addInitScript(extra.init);
  const page = await ctx.newPage();
  const sent: Sent[] = [];
  const setCookies: string[] = [];
  page.on("request", (r) => {
    const p = new URL(r.url()).pathname;
    if (r.method() === "POST" && (p === "/api/v1/t" || p === "/api/v1/t/forget")) sent.push({ path: p, body: JSON.parse(r.postData() ?? "{}") });
  });
  page.on("response", (r) => { r.allHeaders().then((h) => { if (h["set-cookie"]) setCookies.push(r.url()); }, () => { /* the page closed first */ }); });
  return { ctx, page, sent, setCookies };
}
/** What the browser does when a tab is hidden or closed: the emitter sends everything it holds by sendBeacon. */
const hide = (page: Page) => page.evaluate(() => {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
  document.dispatchEvent(new Event("visibilitychange"));
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
});
const search = async (page: Page, q: string) => { await page.locator("#areasearch").fill(q); await page.locator("#areasearch").press("Enter"); };
const vidOf = (page: Page) => page.evaluate(() => { const t = localStorage.getItem("ra-vid"); return t === null ? null : (JSON.parse(t) as { id: string }).id; });
const noCookies = async (ctx: BrowserContext, page: Page) => {
  expect(await ctx.cookies(), "no cookie in the browser").toEqual([]);
  expect(await page.evaluate(() => document.cookie), "document.cookie").toBe("");
};
async function zeroResultSearch(page: Page, q: string) {
  await search(page, q);
  await expect(page.locator(".search-note")).toContainText("No area found");
}
async function recorded(name: (typeof CASES)[number], body: () => Promise<void>) {
  try { await body(); results.set(name, "passed"); } catch (e) { results.set(name, "failed"); throw e; }
}

test("page_view_reaches_event_table", async ({ browser }) => {
  await recorded("page_view_reaches_event_table", async () => {
    const t = tag();
    const { ctx, page } = await open(browser);
    await page.goto(`${BOPAL}?utm_source=${t}`, { waitUntil: "load" });
    await hide(page);
    const r = await until(() => rows<Record<string, unknown>>(`select event_type, page_path, area_path, consent, visitor_hash is not null as has_vid, account_id, anon_id is not null as has_anon, is_bot from analytics.event where utm_source = '${t}' and event_type = 'page_view'`)[0], "the page_view row");
    expect(r).toMatchObject({ page_path: BOPAL, area_path: "gujarat/ahmedabad/bopal", consent: "none", has_vid: false, account_id: null, has_anon: true, is_bot: false });
    await ctx.close();
  });
});

test("search_reaches_event_table", async ({ browser }) => {
  await recorded("search_reaches_event_table", async () => {
    const since = new Date(Date.now() - 5000).toISOString();
    const q = tag();
    const { ctx, page } = await open(browser);
    await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
    await zeroResultSearch(page, q);
    await hide(page);
    const zero = await until(() => rows<{ results: number | null }>(`select results from analytics.event where event_type = 'search' and search_query = '${q}'`)[0], "the zero-result search row");
    expect(zero.results, "a search with no result is stored with n = 0, not null").toBe(0);
    await search(page, "Bopal"); // a real match: goes to the page
    await page.waitForURL("**/bopal");
    await hide(page);
    const hit = await until(() => rows<{ results: number }>(`select results from analytics.event where event_type = 'search' and search_query = 'bopal' and received_at > '${since}'`)[0], "the matching search row");
    expect(hit.results).toBeGreaterThanOrEqual(1);
    await until(() => rows<{ n: number }>(`select count(*)::int n from analytics.event where event_type = 'page_view' and page_path = '${BOPAL}' and received_at > '${since}'`)[0].n >= 1, "the page_view of the client-side navigation");
    await ctx.close();
  });
});

test("no_cookie_before_choice", async ({ browser }) => {
  await recorded("no_cookie_before_choice", async () => {
    const { ctx, page, sent, setCookies } = await open(browser);
    await page.goto(BOPAL, { waitUntil: "load" });
    await expect(page.locator("#consent")).toBeVisible(); // no choice made
    await zeroResultSearch(page, tag());
    await hide(page);
    await until(() => sent.length > 0, "the analytics request (the test must not pass on silence)");
    for (const s of sent) { expect(s.body.consent).not.toBe("granted"); expect(s.body).not.toHaveProperty("vid"); }
    expect(await vidOf(page)).toBeNull();
    expect(setCookies, "no response set a cookie").toEqual([]);
    await noCookies(ctx, page);
    await ctx.close();
  });
});

test("accept_sets_consent_id", async ({ browser }) => {
  await recorded("accept_sets_consent_id", async () => {
    const q = tag();
    const { ctx, page, sent, setCookies } = await open(browser);
    await page.goto(BOPAL, { waitUntil: "load" });
    await page.locator('[data-consent="accept"]').click();
    const vid = await until(() => vidOf(page), "the visitor id in browser storage");
    expect(vid).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
    await zeroResultSearch(page, q);
    await hide(page);
    const r = await until(() => rows<{ consent: string }>(`select consent from analytics.event where search_query = '${q}' and visitor_hash = decode('${vidHash(vid)}', 'hex')`)[0], "the event stored under the id's hash");
    expect(r.consent).toBe("granted");
    expect(sent.some((s) => s.body.vid === vid && s.body.consent === "granted")).toBe(true);
    expect(sql(`select count(*) from analytics.event where search_query = '${q}' and visitor_hash is null`), "the raw id is never what is stored: only its hash").toBe("0");
    expect(setCookies).toEqual([]);
    await noCookies(ctx, page);
    await ctx.close();
  });
});

test("reject_deletes_id_and_events", async ({ browser }) => {
  await recorded("reject_deletes_id_and_events", async () => {
    const q1 = tag(), q2 = tag();
    const { ctx, page, sent } = await open(browser);
    await page.goto(BOPAL, { waitUntil: "load" });
    await page.locator('[data-consent="accept"]').click();
    const vid = (await until(() => vidOf(page), "the visitor id"))!;
    const hash = vidHash(vid);
    await zeroResultSearch(page, q1);
    await hide(page);
    await until(() => visitorRows(hash) >= 1, "events stored under the id");
    await page.locator("[data-consent-open]").click(); // footer: Privacy choices
    await page.locator('[data-consent="reject"]').click();
    await until(async () => (await vidOf(page)) === null, "the id removed from browser storage");
    expect(sent.some((s) => s.path === "/api/v1/t/forget" && s.body.vid === vid), "the forget request carried the id").toBe(true);
    await until(() => visitorRows(hash) === 0, "every event stored under the id deleted");
    await zeroResultSearch(page, q2);
    await hide(page);
    const after = await until(() => rows<{ has_vid: boolean }>(`select visitor_hash is not null as has_vid from analytics.event where search_query = '${q2}'`)[0], "an event after the withdrawal");
    expect(after.has_vid, "after Reject nothing is stored under an id").toBe(false);
    expect(visitorRows(hash), "and the old rows did not come back").toBe(0);
    await ctx.close();
  });
});

test("dnt_and_gpc_store_hourly_count_only", async ({ browser }) => {
  await recorded("dnt_and_gpc_store_hourly_count_only", async () => {
    for (const [kind, headers] of [["dnt", { DNT: "1" }], ["gpc", { "Sec-GPC": "1" }]] as const) {
      // A real page nobody else is browsing in this test run (an unmatched URL renders an error shell without the layout scripts, so it cannot be used).
      const path = kind === "dnt" ? "/how-we-calculate" : "/terms";
      const since = sql("select clock_timestamp()");
      const count = () => Number(sql(`select coalesce(sum(events), 0) from analytics.dnt_hour where page_path = '${path}' and event_type = 'page_view'`));
      const before = count();
      const { ctx, page, sent } = await open(browser, { headers });
      await page.goto(path, { waitUntil: "load" });
      await hide(page);
      await until(() => sent.length > 0, `${kind}: the page's request`);
      await until(() => count() > before, `${kind}: the hourly count to rise from ${before}`);
      expect(sql(`select count(*) from analytics.event where page_path = '${path}' and received_at > '${since}'`), `${kind}: no per-visit event row`).toBe("0");
      await ctx.close();
    }
    // the page itself also honours the signal: even after Accept it makes and sends no id
    const { ctx, page, sent } = await open(browser, { init: () => Object.defineProperty(navigator, "globalPrivacyControl", { value: true }) });
    await page.goto(BOPAL, { waitUntil: "load" });
    await page.locator('[data-consent="accept"]').click();
    await page.waitForTimeout(300);
    await hide(page);
    await until(() => sent.length > 0, "a request from the GPC page");
    expect(await vidOf(page), "no id made under GPC").toBeNull();
    for (const s of sent) expect(s.body).not.toHaveProperty("vid");
    await ctx.close();
  });
});

test("copy_matches_browser_traffic", async ({ browser }) => {
  await recorded("copy_matches_browser_traffic", async () => {
    const t = tag();
    const { ctx, page, sent, setCookies } = await open(browser);
    await page.goto(`${BOPAL}?utm_source=${t}`, { waitUntil: "load" });
    const bar = (await page.locator("#consent .consent-text").innerText()).replace(/\s+/g, " ");
    expect(bar, "the consent bar says what the copy file says").toContain(CONSENT_SUMMARY);
    await zeroResultSearch(page, tag());
    await hide(page);
    await page.locator('[data-consent="accept"]').click();
    await zeroResultSearch(page, tag());
    await hide(page);
    await page.locator("[data-consent-open]").click();
    await page.locator('[data-consent="reject"]').click();
    await page.waitForTimeout(500);
    await hide(page);
    await until(() => sent.length >= 3, "three requests across the visit");
    // 1. the wire carries only the fields the collector contract and the notice cover
    const BATCH = new Set(["v", "consent", "vid", "ref", "utm", "events"]);
    const EVENT = new Set(["type", "path", "area", "project", "q", "n", "ms", "pct", "name", "value", "props"]);
    const PROPS = new Set(["ptype", "budget", "target", "status", "kind", "err"]);
    for (const s of sent.filter((x) => x.path === "/api/v1/t")) {
      for (const k of Object.keys(s.body)) expect(BATCH.has(k), `batch field ${k}`).toBe(true);
      for (const e of s.body.events as Record<string, unknown>[]) {
        for (const k of Object.keys(e)) expect(EVENT.has(k), `event field ${k}`).toBe(true);
        for (const k of Object.keys((e.props as object) ?? {})) expect(PROPS.has(k), `props key ${k}`).toBe(true);
      }
    }
    // 2. what was sent before the choice carries no id; the id appears only after Accept; the forget goes with the id that was sent
    const first = sent.find((s) => s.path === "/api/v1/t")!;
    expect(first.body.consent).not.toBe("granted");
    expect(first.body).not.toHaveProperty("vid");
    const granted = sent.filter((s) => s.body.consent === "granted");
    expect(granted.length).toBeGreaterThan(0);
    expect(sent.find((s) => s.path === "/api/v1/t/forget")?.body.vid).toBe(granted[0].body.vid);
    // 3. no cookie, ever
    expect(setCookies).toEqual([]);
    await noCookies(ctx, page);
    // 4. what is stored for a visit before any choice is a subset of the columns the notice lists
    const row = await until(() => rows<Record<string, unknown>>(`select to_jsonb(e) as r from analytics.event e where utm_source = '${t}' and event_type = 'page_view'`)[0], "the stored visit row");
    const stored = Object.entries((row as unknown as { r: Record<string, unknown> }).r).filter(([, v]) => v !== null && v !== false).map(([k]) => k);
    const listed = new Set<string>([...NO_CONSENT_STORED.flatMap((f) => f.columns), ...Object.keys(TECHNICAL_COLUMNS)]);
    expect(stored.filter((k) => !listed.has(k)), "stored columns the notice does not list").toEqual([]);
    // 5. the privacy notice and cookie list say the same as the browser did
    const text = (s: string) => s.replace(/\s+/g, " ");
    await page.goto("/privacy", { waitUntil: "load" });
    const privacy = text(await page.locator("main").innerText());
    for (const f of NO_CONSENT_STORED) expect(privacy, `privacy notice: ${f.id}`).toContain(text(f.text));
    expect(privacy).toContain(text(DNT_COPY));
    await page.goto("/cookies", { waitUntil: "load" });
    const cookies = text(await page.locator("main").innerText());
    expect(cookies).toContain("ra-vid");
    expect(cookies).toMatch(/sets no cookies at all/);
    expect(await page.locator("main tbody tr", { hasText: "ra-vid" }).innerText()).toMatch(/Browser storage/);
    await ctx.close();
  });
});

// Not a launch-check case (the check lists exactly seven), but run with them: the collector keeps a 30-day tombstone for a withdrawn id and
// drops later events carrying it, so the page must never send the old id again and a re-grant must use a new one.
test("withdrawn_id_is_never_reused", async ({ browser }) => {
  try { await withdrawnIdBody(browser); results.set("withdrawn_id_is_never_reused", "passed"); } catch (e) { results.set("withdrawn_id_is_never_reused", "failed"); throw e; }
});
async function withdrawnIdBody(browser: Browser) {
  const q1 = tag(), q2 = tag(), q3 = tag();
  const { ctx, page, sent } = await open(browser);
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.locator('[data-consent="accept"]').click();
  const old = (await until(() => vidOf(page), "the first id"))!;
  await zeroResultSearch(page, q1);
  await hide(page);
  await until(() => visitorRows(vidHash(old)) >= 1, "events under the first id");
  await zeroResultSearch(page, q2); // queued, not yet sent
  await page.locator("[data-consent-open]").click();
  await page.locator('[data-consent="reject"]').click();
  await hide(page); // a late beacon after the withdrawal
  await until(() => sent.some((s) => s.path === "/api/v1/t/forget"), "the forget request");
  await page.waitForTimeout(1500);
  expect(visitorRows(vidHash(old)), "no event under the withdrawn id").toBe(0);
  const afterForget = sent.slice(sent.findIndex((s) => s.path === "/api/v1/t/forget") + 1);
  expect(afterForget.filter((s) => s.body.vid === old), "nothing sent with the old id after the withdrawal").toEqual([]);
  await page.locator("[data-consent-open]").click();
  await page.locator('[data-consent="accept"]').click();
  const fresh = (await until(() => vidOf(page), "a new id"))!;
  expect(fresh).not.toBe(old);
  await zeroResultSearch(page, q3);
  await hide(page);
  await until(() => rows<{ n: number }>(`select count(*)::int n from analytics.event where search_query = '${q3}' and visitor_hash = decode('${vidHash(fresh)}', 'hex')`)[0].n === 1, "the re-grant's event under the new id");
  expect(visitorRows(vidHash(old))).toBe(0);
  await ctx.close();
}

test("pre_choice_page_view_not_linked_to_id", async ({ browser }) => {
  try {
    const t = tag(), q = tag();
    const { ctx, page } = await open(browser);
    await page.goto(`${BOPAL}?utm_source=${t}`, { waitUntil: "load" });
    await page.locator('[data-consent="accept"]').click(); // well inside the 4 s batching delay
    const vid = (await until(() => vidOf(page), "the id"))!;
    await zeroResultSearch(page, q);
    await hide(page);
    const pv = await until(() => rows<{ consent: string; has_vid: boolean }>(`select consent, visitor_hash is not null as has_vid from analytics.event where utm_source = '${t}' and event_type = 'page_view'`)[0], "the pre-choice page_view");
    expect(pv).toEqual({ consent: "none", has_vid: false });
    await until(() => rows<{ n: number }>(`select count(*)::int n from analytics.event where search_query = '${q}' and visitor_hash = decode('${vidHash(vid)}', 'hex')`)[0].n === 1, "the post-choice event under the id");
    expect(visitorRows(vidHash(vid)), "only post-choice rows carry the id").toBe(1 + Number(sql(`select count(*) from analytics.event where visitor_hash = decode('${vidHash(vid)}', 'hex') and event_type <> 'search'`)));
    await ctx.close();
    results.set("pre_choice_page_view_not_linked_to_id", "passed");
  } catch (e) { results.set("pre_choice_page_view_not_linked_to_id", "failed"); throw e; }
});

test("reordered_beacon_after_forget_stores_nothing", async ({ browser }) => {
  try {
    const q = tag();
    const { ctx, page, sent } = await open(browser);
    let held: import("@playwright/test").Route | null = null;
    await page.route("**/api/v1/t", async (route) => {
      const body = route.request().postData() ?? "";
      if (!held && body.includes(q)) { held = route; return; } // the granted batch is delayed in the network
      await route.continue();
    });
    await page.goto(BOPAL, { waitUntil: "load" });
    await page.locator('[data-consent="accept"]').click();
    const vid = (await until(() => vidOf(page), "the id"))!;
    await zeroResultSearch(page, q);
    await hide(page); // sendBeacon of the granted batch: held
    await until(() => held !== null, "the granted batch to be held");
    await page.locator("[data-consent-open]").click();
    await page.locator('[data-consent="reject"]').click();
    await until(() => sent.some((s) => s.path === "/api/v1/t/forget"), "the forget request");
    // the server COMMITTED the withdrawal: its tombstone exists (not merely "the browser sent /forget")
    await until(() => sql(`select count(*) from analytics.forgotten_visitor where visitor_hash = decode('${vidHash(vid)}', 'hex')`) === "1", "the tombstone row for the id");
    expect(visitorRows(vidHash(vid)), "nothing stored while the batch is held").toBe(0);
    // negative control (E2E_DISABLE_TOMBSTONE=1): remove THIS test id's tombstone, as if migration 0039 were absent; this case must then fail
    if (process.env.E2E_DISABLE_TOMBSTONE === "1") sql(`delete from analytics.forgotten_visitor where visitor_hash = decode('${vidHash(vid)}', 'hex')`);
    const late = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/v1/t" && r.request().postData()?.includes(q) === true);
    await (held as unknown as import("@playwright/test").Route).continue(); // now the old batch lands, after the forget
    expect((await late).status(), "the late batch is answered 204 and dropped").toBe(204);
    await page.waitForTimeout(1000);
    expect(visitorRows(vidHash(vid)), "the late batch stored nothing under the withdrawn id").toBe(0);
    expect(sql(`select count(*) from analytics.event where search_query = '${q}'`), "and no row of that search exists at all").toBe("0");
    await ctx.close();
    results.set("reordered_beacon_after_forget_stores_nothing", "passed");
  } catch (e) { results.set("reordered_beacon_after_forget_stores_nothing", "failed"); throw e; }
});
