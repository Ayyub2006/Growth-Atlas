import { expect, test } from "@playwright/test";
import fs from "fs";
import { startStreamProxy } from "./helpers/stream-proxy";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:8088";

// Reserved geometry (CLS) guard. Cold first visits at 360 px with 100 ms latency, so the HTML streams in pieces while the page paints.
// Every load must stay under 0.05; the worst load and what moved are printed so a regression names its culprit.
// Pages cycle so each page type is hit; LOADS is 30 (Nash's gate). A load with no layout-shift observer reads as a failure, never a pass.
const ROUTES = (process.env.CLS_ROUTES || "/,/gujarat,/gujarat/ahmedabad,/gujarat/ahmedabad/bopal,/projects/37290").split(",");
const LOADS = Number(process.env.CLS_LOADS ?? 30);
const LIMIT = 0.05;
// every element that starts a grid cell or a landmark: the page is delivered cut before each of them
const ELEMENT_START = /<div (?:class="(?:span-|g-strip|card|slot|hero|wrap)|style="order)|<footer|<main|<header|<section|<div class="consentbar"|<div class="previewband"/;

type Shift = { value: number; at: number; sources: string[] };

function observe() {
  const w = window as unknown as { __shifts: Shift[]; __ok: boolean };
  w.__shifts = []; w.__ok = false;
  const label = (n: Node | null) => { const e = n as Element | null; return e && e.tagName ? `${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}${typeof e.className === "string" && e.className ? "." + e.className.split(" ").join(".") : ""}` : "?"; };
  try {
    new PerformanceObserver((l) => l.getEntries().forEach((e) => {
      const s = e as unknown as { value: number; hadRecentInput: boolean; sources?: { node: Node | null }[] };
      if (!s.hadRecentInput) w.__shifts.push({ value: s.value, at: Math.round(e.startTime), sources: (s.sources ?? []).map((x) => label(x.node)) });
    })).observe({ type: "layout-shift", buffered: true });
    w.__ok = true;
  } catch { /* __ok stays false: the load fails */ }
}

test(`streaming HTML: ${LOADS} cold loads at 360 px with 100 ms latency: CLS < ${LIMIT} every time`, async ({ browser }) => {
  test.setTimeout(30_000 + LOADS * 12_000);
  // The HTML arrives one page element at a time, 100 ms apart, so the browser paints EVERY partial state of the page (a slow link
  // delivers it in steps, and which step gets painted is luck; here none is skipped).: the first paint happens while most of the page has not streamed in yet
  const proxy = await startStreamProxy(BASE, { cutBefore: ELEMENT_START, delayMs: Number(process.env.CLS_DELAY ?? 100) });
  let hydr = 0;
  const worst: { route: string; cls: number; shifts: Shift[] }[] = [];
  const all: number[] = [];
  for (let i = 0; i < LOADS; i++) {
    const route = ROUTES[i % ROUTES.length];
    const ctx = await browser.newContext({ viewport: { width: 360, height: 740 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    const page = await ctx.newPage();
    await page.addInitScript(observe);
    const cdp = await ctx.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: Number(process.env.CLS_CPU ?? 4) }); // Moto G4 class: hydration is slow, so layout that waits for it shows
    page.on("console", (m) => { if (/Minified React error #418|hydrat/i.test(m.text())) hydr++; });
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 100, downloadThroughput: -1, uploadThroughput: -1 });
    await page.goto(proxy.origin + route, { waitUntil: "load" });
    await page.waitForTimeout(2500); // late ad feed, consent measurement, hydration
    const r = await page.evaluate(() => { const w = window as unknown as { __shifts: Shift[]; __ok: boolean }; return { ok: w.__ok, shifts: w.__shifts }; });
    expect(r.ok, "layout-shift observer installed").toBe(true);
    const cls = r.shifts.reduce((a, s) => a + s.value, 0);
    all.push(cls);
    if (cls >= LIMIT / 2) worst.push({ route, cls, shifts: r.shifts });
    await ctx.close();
  }
  await proxy.close();
  const max = Math.max(...all);
  fs.mkdirSync("test-results", { recursive: true });
  console.log("CLS cold loads", JSON.stringify({ loads: LOADS, max: +max.toFixed(4), over: all.filter((c) => c >= LIMIT).length, hydrationErrors: hydr, worst }));
  expect(max, `worst of ${LOADS} loads`).toBeLessThan(LIMIT);
});
