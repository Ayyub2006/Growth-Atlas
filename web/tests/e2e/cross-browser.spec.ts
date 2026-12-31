import { execFileSync } from "child_process";
import { expect, firefox, test, webkit, type BrowserType } from "@playwright/test";
import { startStreamProxy } from "./helpers/stream-proxy";
import { writeReceipt, type CaseStatus } from "./helpers/receipt";

// Launch check 8 (deploy/launch_check.sh): Firefox and WebKit first visits stay visually still while the page streams in, and a server
// error after the first part of a page was sent still ends in the error page. Chromium has the layout-shift API; Firefox and WebKit do
// not, so this spec measures the movement itself: every animation frame it compares the start edge of each top-level block with its position in the
// previous frame and scores a move the way the layout-shift metric does (share of the viewport affected x distance moved / viewport side).
// The sampler is proven first on a deliberate move in each engine, so a score of 0 cannot mean "the sampler sees nothing".
const CASES = ["firefox_first_visit_cls_ok", "webkit_first_visit_cls_ok", "stream_error_shows_error_page"] as const;
const results = new Map<string, CaseStatus>();
const detail: Record<string, unknown> = {};
test.describe.configure({ mode: "serial" });
test.afterAll(() => writeReceipt("perf/cross-browser.json", CASES, results, { detail }));

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:8088";
const LOADS = Number(process.env.XB_LOADS ?? 8);
const LIMIT = 0.05;
const ROUTES = ["/gujarat/ahmedabad/bopal", "/gujarat/ahmedabad", "/"];
const ELEMENT_START = /<div (?:class="(?:span-|g-strip|card|slot|hero|wrap)|style="order)|<footer|<main|<header|<section|<div class="consentbar"|<div class="previewband"/;

/** Installed before any page script. window.__shift = running score; window.__sampleOk = frames sampled. */
function sampler() {
  const w = window as unknown as { __shift: number; __frames: number; __moves: string[] };
  w.__shift = 0; w.__frames = 0; w.__moves = [];
  const prev = new WeakMap<Element, DOMRect>();
  const SEL = ".top, .previewband, main .grid12 > *, main .wrap > *, footer, .consentbar";
  const tick = () => {
    const vw = innerWidth, vh = innerHeight;
    let impact = 0, dist = 0;
    for (const e of Array.from(document.querySelectorAll(SEL))) {
      if (getComputedStyle(e).visibility === "hidden") { prev.delete(e); continue; } // not painted: the metric ignores it, and so does its first visible frame
      const r = e.getBoundingClientRect(), p = prev.get(e);
      prev.set(e, r);
      if (!p || (p.width === 0 && p.height === 0)) continue; // new, or not drawn before (display:none): appearing is not moving
      const d = Math.max(Math.abs(r.top - p.top), Math.abs(r.left - p.left));
      if (d < 1) continue; // like the metric: only a change of the block's START edge is a shift; a block growing in place is not
      const clip = (b: DOMRect) => Math.max(0, Math.min(b.right, vw) - Math.max(b.left, 0)) * Math.max(0, Math.min(b.bottom, vh) - Math.max(b.top, 0));
      const area = Math.max(clip(r), clip(p));
      if (area <= 0) continue; // moved entirely off screen: not a visible shift
      impact += area / (vw * vh);
      dist = Math.max(dist, d / Math.max(vw, vh));
      w.__moves.push(`${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}.${String(e.className).split(" ")[0]}`);
    }
    w.__shift += Math.min(1, impact) * Math.min(1, dist);
    w.__frames++;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
const read = (page: import("@playwright/test").Page) => page.evaluate(() => { const w = window as unknown as { __shift: number; __frames: number; __moves: string[] }; return { shift: w.__shift, frames: w.__frames, moves: Array.from(new Set(w.__moves)) }; });

async function recorded(name: (typeof CASES)[number], body: () => Promise<void>) {
  try { await body(); results.set(name, "passed"); } catch (e) { results.set(name, "failed"); throw e; }
}

for (const [name, type] of [["firefox", firefox], ["webkit", webkit]] as [string, BrowserType][]) {
  test(`${name}_first_visit_cls_ok`, async () => {
    test.setTimeout(60_000 + LOADS * 25_000);
    await recorded(`${name}_first_visit_cls_ok` as (typeof CASES)[number], async () => {
      const browser = await type.launch();
      // headless WebKit draws only a few frames a second: give every partial state long enough to be sampled
      const proxy = await startStreamProxy(BASE, { cutBefore: ELEMENT_START, delayMs: name === "webkit" ? 300 : 100 });
      try {
        // positive control: a block that appears above existing content is scored well over the limit in this engine
        const c0 = await browser.newContext({ viewport: { width: 360, height: 740 } });
        const p0 = await c0.newPage();
        await p0.addInitScript(sampler);
        await p0.goto(`${BASE}/privacy`, { waitUntil: "load" });
        await p0.waitForTimeout(500);
        const before = await read(p0);
        await p0.evaluate(() => { const d = document.createElement("div"); d.style.cssText = "height:200px"; document.querySelector("main")!.prepend(d); });
        await p0.waitForTimeout(name === "webkit" ? 1500 : 300);
        const control = await read(p0);
        expect(control.frames, "the sampler is running").toBeGreaterThan(2);
        expect(control.shift - before.shift, `the sampler sees a deliberate 200 px push in ${name}`).toBeGreaterThan(0.1);
        await c0.close();
        const scores: { route: string; shift: number; moves: string[] }[] = [];
        for (let i = 0; i < LOADS; i++) {
          const route = ROUTES[i % ROUTES.length];
          const ctx = await browser.newContext({ viewport: { width: 360, height: 740 } });
          const page = await ctx.newPage();
          await page.addInitScript(sampler);
          await page.goto(proxy.origin + route, { waitUntil: "load" });
          await page.waitForTimeout(name === "webkit" ? 3000 : 1500);
          const r = await read(page);
          expect(r.frames, `${name} sampled frames on load ${i}`).toBeGreaterThan(5);
          scores.push({ route, shift: +r.shift.toFixed(4), moves: r.moves });
          await ctx.close();
        }
        const max = Math.max(...scores.map((s) => s.shift));
        detail[`${name}_first_visit`] = { loads: LOADS, max, limit: LIMIT, scores, control: +(control.shift - before.shift).toFixed(3) };
        console.log(`${name} first-visit shift`, JSON.stringify(detail[`${name}_first_visit`]));
        expect(max, `worst of ${LOADS} ${name} loads`).toBeLessThan(LIMIT);
      } finally { await proxy.close(); await browser.close(); }
    });
  });
}

test("stream_error_shows_error_page", async () => {
  test.setTimeout(120_000);
  await recorded("stream_error_shows_error_page", async () => {
    // A throwaway copy of the web image with the test-only route switched on (app/e2e-stream-error: 404 everywhere else). It is named
    // for this run and removed by its own id; nothing else on the host is touched.
    const port = 31000 + Math.floor(Math.random() * 900);
    const image = process.env.WEB_IMAGE ?? "realty-atlas-web:latest";
    const id = execFileSync("docker", ["run", "-d", "--memory", "512m", "--network", "host", "-e", `PORT=${port}`, "-e", "HOSTNAME=127.0.0.1", "-e", "E2E_STREAM_ERROR_ROUTE=1", "-e", "API_URL=http://127.0.0.1:1", image], { encoding: "utf8" }).trim();
    try {
      const base = `http://127.0.0.1:${port}`;
      for (let i = 0; i < 40; i++) { try { if ((await fetch(`${base}/healthz`)).ok) break; } catch { /* starting */ } await new Promise((r) => setTimeout(r, 500)); }
      const seen: Record<string, unknown> = {};
      for (const [name, type] of [["chromium", undefined], ["firefox", firefox], ["webkit", webkit]] as [string, BrowserType | undefined][]) {
        const browser = type ? await type.launch() : await (await import("@playwright/test")).chromium.launch();
        const page = await (await browser.newContext()).newPage();
        const res = await page.goto(`${base}/e2e-stream-error`, { waitUntil: "load" });
        expect(res?.status(), `${name}: the response had already started with 200 when the error happened (it is a stream error, not a 500 page)`).toBe(200);
        await expect(page.getByRole("heading", { name: "The Atlas could not load this page" }), `${name}: the error page replaces the half-sent page`).toBeVisible({ timeout: 15_000 });
        await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
        const text = (await page.locator("body").innerText()).trim();
        expect(text.length, `${name}: the page is not blank`).toBeGreaterThan(40);
        seen[name] = { status: res?.status(), headingVisible: true, textLength: text.length };
        await browser.close();
      }
      detail.stream_error = seen;
    } finally { execFileSync("docker", ["rm", "-fv", id]); }
  });
});
