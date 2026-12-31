import { expect, test } from "@playwright/test";

// A region that can scroll sideways must be keyboard-focusable and named (axe: scrollable-region-focusable), on a phone.
test.use({ viewport: { width: 390, height: 844 } });
for (const path of ["/cookies", "/gujarat/ahmedabad/bopal"]) {
  test(`${path}: every sideways-scrolling table wrapper is focusable and labelled`, async ({ page }) => {
    await page.goto(path);
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    const wraps = page.locator(".tablewrap");
    const n = await wraps.count();
    expect(n).toBeGreaterThan(0);
    for (let i = 0; i < n; i++) {
      const w = wraps.nth(i);
      await expect(w).toHaveAttribute("tabindex", "0");
      await expect(w).toHaveAttribute("aria-label", /\S/);
    }
  });
}
