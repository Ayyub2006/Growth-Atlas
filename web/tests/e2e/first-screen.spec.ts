import { expect, test } from "@playwright/test";

// Replaces the pre-board Hero first-screen spec (data-hero hooks no longer render on these pages).
// Codex live QA 2026-11-26 (acde334): on a first, unconsented phone visit the fixed consent bar covers the bottom of the
// screen. A sourced number (a board KPI: large figure) must be fully readable ABOVE that bar, and the board header must
// stay compact (one brand row + one scrolling nav row).
const VIEWPORTS = [{ width: 320, height: 800 }, { width: 360, height: 800 }, { width: 375, height: 812 }, { width: 390, height: 844 }];
const PAGES = { india: "/", gujarat: "/gujarat", ahmedabad: "/gujarat/ahmedabad", bopal: "/gujarat/ahmedabad/bopal", surat: "/gujarat/surat", vadodara: "/gujarat/vadodara" }; // Surat and Vadodara joined 2026-11-30 (template 1)

for (const vp of VIEWPORTS) {
  for (const [name, path] of Object.entries(PAGES)) {
    test(`first unconsented screen ${vp.width}x${vp.height}: ${name} shows a sourced KPI above the consent bar`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: vp }); // fresh context = no consent stored
      const page = await ctx.newPage();
      await page.goto(path, { waitUntil: "load" });
      await page.evaluate(() => document.fonts.ready); // measure the settled, web-font layout (Codex: the sample line wraps once fonts load)
      const m = await page.evaluate(() => {
        const bar = document.getElementById("consent");
        const barTop = bar && getComputedStyle(bar).display !== "none" ? bar.getBoundingClientRect().top : innerHeight;
        const h1 = document.querySelector(".tpl-board h1")!.getBoundingClientRect();
        // a KPI = a large-type figure (>= 26px) containing a digit, below the page title
        const kpi = [...document.querySelectorAll(".tpl-board div, .tpl-board b")].find((e) => {
          const cs = getComputedStyle(e), r = e.getBoundingClientRect();
          return e.children.length === 0 && /\d/.test(e.textContent ?? "") && parseFloat(cs.fontSize) >= 26 && r.top >= h1.bottom - 1 && r.height > 0;
        });
        const header = document.querySelector(".tpl-board header")!.getBoundingClientRect();
        // the figure's label lives in its card/container: the whole container must clear the bar, and carry words
        const box = kpi?.parentElement;
        const label = (box?.textContent ?? "").replace(kpi?.textContent ?? "", "").trim();
        // content bottom (figure, label, sample line), not the card's padding
        const kpiBottom = box ? Math.max(...[...box.children].map((e) => e.getBoundingClientRect().bottom)) : null;
        return { barTop, consentShown: barTop < innerHeight, kpiBottom, label, headerH: header.height };
      });
      expect(m.consentShown, `${name}: the first visit shows the consent bar`).toBe(true);
      expect(m.kpiBottom, `${name}: has a KPI figure`).not.toBeNull();
      expect(m.kpiBottom!, `${name}: first KPI and its label end at ${Math.round(m.kpiBottom!)}px, consent bar starts at ${Math.round(m.barTop)}px`).toBeLessThanOrEqual(m.barTop);
      expect(m.label, `${name}: the KPI carries a readable label`).toMatch(/[a-z]{4,}/i);
      expect(m.headerH, `${name}: board header is compact on a phone`).toBeLessThanOrEqual(110);
      expect(await page.evaluate(() => document.documentElement.scrollWidth), `${name}: no sideways scroll`).toBeLessThanOrEqual(vp.width);
      await ctx.close();
    });
  }
}

// Codex live QA 2026-11-26: a city with listings but no reviewed areas (Surat) led with zero KPIs and an empty map; its
// first screen must show no zero-area KPI or empty map panel. (2026-11-30: Surat now HAS area ranges, so "a rupee range above the consent bar"
// is no longer a property of this page; its first KPI above the bar is checked by the generic loop above, which now includes Surat and Vadodara.)
for (const vp of VIEWPORTS) {
  test(`first unconsented screen ${vp.width}x${vp.height}: Surat has no zero-area KPI and no empty map panel`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: vp });
    const page = await ctx.newPage();
    await page.goto("/gujarat/surat", { waitUntil: "load" });
    await page.evaluate(() => document.fonts.ready);
    const m = await page.evaluate(() => {
      const barTop = document.getElementById("consent")!.getBoundingClientRect().top;
      const visible = (e: Element) => { const r = e.getBoundingClientRect(); return r.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
      const price = [...document.querySelectorAll(".tpl-board div, .tpl-board b")].find((e) => e.children.length === 0 && /₹/.test(e.textContent ?? "") && parseFloat(getComputedStyle(e).fontSize) >= 20 && visible(e));
      const zeros = [...document.querySelectorAll(".tpl-board *")].filter((e) => e.children.length === 0 && visible(e) && e.getBoundingClientRect().top < barTop && /^(0 areas?|All 0 areas|0)$/.test((e.textContent ?? "").trim())).map((e) => e.textContent);
      const emptyMap = [...document.querySelectorAll(".tpl-board *")].some((e) => e.children.length === 0 && visible(e) && /Area-level detail is not published/.test(e.textContent ?? ""));
      return { barTop, priceBottom: price ? price.getBoundingClientRect().bottom : null, priceText: price?.textContent, zeros, emptyMap };
    });
    expect(m.priceBottom, "Surat shows a rupee range somewhere on the page").not.toBeNull();
    expect(m.zeros, "no zero-area KPI or tab is shown").toEqual([]);
    expect(m.emptyMap, "no empty area-map panel").toBe(false);
    await ctx.close();
  });
}
