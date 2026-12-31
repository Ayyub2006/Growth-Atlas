import { expect, test } from "@playwright/test";
import { kb, metrics, mobilePage, total } from "./helpers/vitals";

// Core Web Vitals on the release-3 boards (the old perf.spec.ts drives old-template controls). Mobile 360px, 4x CPU,
// Slow 4G, cold cache, first unconsented visit; the interaction for INP is the consent bar's Reject tap (every page has it).
// Release criteria (DATA_PUBLIC_LAUNCH.md): LCP < 2.5 s, CLS < 0.1, INP < 200 ms. Soft asserts: every number is reported.
for (const path of ["/", "/gujarat/surat", "/gujarat/ahmedabad/bopal"]) {
  test(`vitals ${path} @360 slow 4G`, async ({ browser }) => {
    const { ctx, page, net } = await mobilePage(browser);
    await page.goto(path, { waitUntil: "load" });
    await page.waitForTimeout(1500);
    await page.locator('[data-consent="reject"]').tap();
    await page.waitForTimeout(500);
    const m = await metrics(page);
    console.log(`VITALS ${path}`, JSON.stringify({ LCP_ms: Math.round(m.lcp), CLS: +m.cls.toFixed(4), INP_ms: Math.round(m.inp), JS_KB: kb(net.bytes.Script), total_KB: kb(total(net)) }));
    expect.soft(m.lcp, "LCP ms").toBeLessThan(2500);
    expect.soft(m.cls, "CLS").toBeLessThan(0.1);
    expect.soft(m.inp, "INP ms").toBeLessThan(200);
    await ctx.close();
  });
}
