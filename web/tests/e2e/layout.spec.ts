import { expect, test } from "@playwright/test";
import fs from "fs";

const WIDTHS = [320, 360, 768, 1440];
const SCHEMES = ["light", "dark"] as const;
const PAGES = ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal", "/data-credits", "/nowhere-at-all"];
fs.mkdirSync("qa-shots", { recursive: true });

for (const scheme of SCHEMES) {
  for (const width of WIDTHS) {
    test(`no horizontal scroll at ${width}px, ${scheme}`, async ({ browser }) => {
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme });
      const page = await ctx.newPage();
      for (const path of PAGES) {
        await page.goto(path, { waitUntil: "load" });
        const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(over, `${path} overflows by ${over}px at ${width}px ${scheme}`).toBeLessThanOrEqual(0);
        const name = path === "/" ? "india" : path.replace(/\//g, "_").slice(1);
        await page.screenshot({ path: `qa-shots/${name}-${width}-${scheme}.png`, fullPage: false });
      }
      await ctx.close();
    });
  }
}
