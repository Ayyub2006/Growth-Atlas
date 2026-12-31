import type { Page } from "@playwright/test";

// Budgets (Nash): mobile, Moto G4 class CPU (4x), Slow 4G (1.6 Mbps down, 150 ms RTT).
export const BUDGET = { lcpMs: 2000, cls: 0.05, inpMs: 200, jsKB: 120, totalKB: 400 };
export const SLOW_4G = { offline: false, latency: 150, downloadThroughput: Math.round((1.6 * 1024 * 1024) / 8 * 0.9), uploadThroughput: Math.round((750 * 1024) / 8 * 0.9) };

export type Net = { bytes: Record<string, number>; urls: { url: string; status: number }[] };

export type M = { lcp: number | null; cls: number | null; inp: number | null; events?: { name: string; interactionId: number; duration: number; target: string | null }[]; installed: { lcp: boolean; cls: boolean; inp: boolean } };

/** Observers start as null: a dead or missing observer can never read as a good score. */
export function installObservers() {
  const w = window as unknown as { __m: M };
  w.__m = { lcp: null, cls: null, inp: null, installed: { lcp: false, cls: false, inp: false } };
  const watch = (key: "lcp" | "cls" | "inp", type: string, onEntry: (e: PerformanceEntry) => void, extra: object = {}) => {
    try {
      new PerformanceObserver((l) => l.getEntries().forEach(onEntry)).observe({ type, buffered: true, ...extra } as PerformanceObserverInit);
      w.__m.installed[key] = true;
    } catch { /* stays not installed: the test fails */ }
  };
  watch("lcp", "largest-contentful-paint", (e) => { w.__m.lcp = e.startTime; });
  watch("cls", "layout-shift", (e) => { const s = e as unknown as { value: number; hadRecentInput: boolean }; if (!s.hadRecentInput) w.__m.cls = (w.__m.cls ?? 0) + s.value; });
  // INP counts only Event Timing entries that belong to an interaction (interactionId > 0: tap, click, key). pointerover and pointerenter have
  // interactionId 0 and are NOT INP candidates (web-vitals InteractionManager skips them). One interaction = the longest of its events.
  const longest = new Map<number, number>();
  w.__m.events = [];
  watch("inp", "event", (e) => {
    const ev = e as PerformanceEntry & { interactionId?: number; target?: Element | null };
    w.__m.events!.push({ name: e.name, interactionId: ev.interactionId ?? 0, duration: e.duration, target: ev.target?.tagName ?? null });
    if (!ev.interactionId) return;
    longest.set(ev.interactionId, Math.max(longest.get(ev.interactionId) ?? 0, e.duration));
    w.__m.inp = Math.max(...longest.values());
  }, { durationThreshold: 16 });
}

export async function mobilePage(browser: import("@playwright/test").Browser, withObservers = true) {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  if (withObservers) await page.addInitScript(installObservers);
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  await cdp.send("Network.emulateNetworkConditions", SLOW_4G);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  const net: Net = { bytes: {}, urls: [] };
  const type = new Map<string, string>();
  cdp.on("Network.responseReceived", (e) => { type.set(e.requestId, e.type); net.urls.push({ url: e.response.url, status: e.response.status }); });
  cdp.on("Network.loadingFinished", (e) => { const t = type.get(e.requestId) ?? "Other"; net.bytes[t] = (net.bytes[t] ?? 0) + e.encodedDataLength; });
  return { ctx, page, net };
}

export const kb = (n: number | undefined) => Math.round((n ?? 0) / 1024);
export const total = (net: Net) => Object.values(net.bytes).reduce((a, b) => a + b, 0);
/** LCP must have arrived (finite, > 0) within 5 s of load, and every observer must be installed. */
export async function metrics(page: Page) {
  await page.waitForFunction(() => { const m = (window as unknown as { __m?: M }).__m; return !!m && m.lcp !== null; }, undefined, { timeout: 5000 });
  const m = await page.evaluate(() => (window as unknown as { __m: M }).__m);
  if (!m.installed.lcp || !m.installed.cls || !m.installed.inp) throw new Error("a performance observer is not installed");
  if (m.lcp === null || !Number.isFinite(m.lcp) || m.lcp <= 0) throw new Error(`LCP not measured (${m.lcp})`);
  if (m.inp === null) throw new Error("no interaction was measured for INP");
  return { lcp: m.lcp, cls: m.cls ?? 0, inp: m.inp };
}

