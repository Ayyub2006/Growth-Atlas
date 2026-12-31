import { expect, test } from "@playwright/test";

// Regression guard for the intermittent React error #418 ("hydration failed", the whole page re-rendered on the client).
// Root cause (2026-11-25): app/error.tsx made the root error boundary wait on its own late-loading client chunk, and when
// that chunk landed after the rest of the shell, React hydrated a tree whose cursor was already inside <main> and gave up.
// It showed on about 1 load in 10 on every route, but only when the scripts arrive slowly: a loopback load with no delay
// almost never hit it. So every load here is a FRESH context (cold cache) with 100 ms of added latency, as on the SSH tunnel.
// This is a SAMPLING check, supported by clean-deploy sampling (0 of 140 loads failed here), not a proof, and it only has power on a path with
// real latency (it failed 7 of 7 routes against a deploy that still carried error.tsx; a loopback server hides the race).
// Do not add an app/error.tsx back (use app/global-error.tsx).
const LOADS = 20;
const ROUTES = ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal", "/projects/37290", "/data-credits", "/privacy"];

for (const route of ROUTES) {
  test(`no hydration error in ${LOADS} cold loads of ${route}`, async ({ browser }) => {
    test.setTimeout(LOADS * 8_000);
    const bad: string[] = [];
    for (let i = 0; i < LOADS; i++) {
      const context = await browser.newContext();
      const page = await context.newPage();
      page.on("pageerror", (e) => bad.push(`#${i} pageerror: ${e.message.slice(0, 160)}`));
      page.on("console", (m) => { if (m.type() === "error") bad.push(`#${i} console: ${m.text().slice(0, 160)}`); });
      const cdp = await context.newCDPSession(page);
      await cdp.send("Network.enable");
      await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 100, downloadThroughput: -1, uploadThroughput: -1 });
      const res = await page.goto(route, { waitUntil: "networkidle" });
      expect(res?.status(), `${route} load #${i}`).toBe(200);
      await page.waitForTimeout(500); // hydration can finish after the network goes idle
      await context.close();
    }
    const hydration = bad.filter((m) => /hydrat|\b418\b|did not match|didn't match/i.test(m));
    expect(hydration, `hydration errors on ${route}`).toEqual([]);
  });
}
