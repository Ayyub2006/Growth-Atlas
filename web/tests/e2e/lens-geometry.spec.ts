import { expect, test } from "@playwright/test";

// The Budget lens loads its code when its section nears the viewport. The box it sits in must neither grow NOR collapse when it
// arrives, or everything below it jumps (a real shift for a reader; it also broke ad-render/house-slots when a slot scrolled into
// view moved away after the lens arrived). Before any fix: 394 px reserved, 922 px loaded at 360 px.
// Asserted twice: the card's height changes by at most 4 px, and the layout-shift entries from the approach and load total < 0.01.
// Pages: a ranged locality, a tracking one (no price), and one whose only ranges are house/plot ranges.
const WIDTHS = [360, 375, 768, 1440];
const PAGES = ["/gujarat/ahmedabad/bopal", "/gujarat/ahmedabad/changodar", "/gujarat/ahmedabad/asarwa", "/gujarat/ahmedabad/bavla"];
for (const width of WIDTHS) {
  for (const path of PAGES) {
    test(`the Budget lens does not move the page when it loads (${width}px, ${path})`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width, height: 700 } });
      const page = await ctx.newPage();
      await page.addInitScript(() => {
        const w = window as unknown as { __cls: number; __src: string[] };
        w.__cls = 0; w.__src = [];
        const nm = (n: Node | null) => { const e = n as Element | null; return e && e.tagName ? `${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}.${String(e.className).split(" ")[0]}` : "?"; };
        new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; sources?: { node: Node | null; previousRect: DOMRect; currentRect: DOMRect }[] }[]) if (!e.hadRecentInput) { w.__cls += e.value; w.__src.push(`${e.value.toFixed(3)} ` + (e.sources ?? []).map((s) => `${nm(s.node)} y${Math.round(s.previousRect.y)}>${Math.round(s.currentRect.y)}`).join(" | ")); } }).observe({ type: "layout-shift", buffered: true });
      });
      await page.goto(path, { waitUntil: "load" });
      await page.waitForTimeout(1000);
      const h = () => page.evaluate(() => Math.round(document.getElementById("budget")!.getBoundingClientRect().height));
      const cls = () => page.evaluate(() => (window as unknown as { __cls: number }).__cls);
      const before = await h();
      const clsBefore = await cls();
      await page.locator("#budget").scrollIntoViewIfNeeded();
      await expect(page.locator("#budget input, #budget select, #budget button").first()).toBeVisible({ timeout: 10_000 }); // the lens itself has loaded
      await page.waitForTimeout(1500);
      const after = await h();
      expect(Math.abs(after - before), `budget card was ${before}px before the lens loaded and ${after}px after`).toBeLessThanOrEqual(4);
      expect((await cls()) - clsBefore, `layout shift from approaching and loading the lens: ${JSON.stringify(await page.evaluate(() => (window as unknown as { __src: string[] }).__src))}`).toBeLessThan(0.01);
      await ctx.close();
    });
  }
}
