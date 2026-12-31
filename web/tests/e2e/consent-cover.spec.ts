import { expect, test } from "@playwright/test";

// First visit on a phone: the fixed consent bar must not hide the Bopal evidence cards or the end of the page.
// Reserved height (body padding while the bar shows) keeps everything reachable; where the first screen is tall enough the first
// card is also fully above the bar without scrolling. Screenshots for review go to qa-shots/final3.
const BOPAL = "/gujarat/ahmedabad/bopal";
const rects = (page: import("@playwright/test").Page) =>
  page.evaluate(() => {
    const r = (e: Element | null) => (e ? e.getBoundingClientRect() : null);
    const bar = r(document.getElementById("consent"));
    const chip = r(document.querySelector(".chip"));
    const foot = r(document.querySelector("footer.footer"));
    return { bar: bar && { top: bar.top, h: bar.height }, chip: chip && { top: chip.top, bottom: chip.bottom }, footBottom: foot && foot.bottom + scrollY, vh: innerHeight, docH: document.documentElement.scrollHeight, scrollY, padBottom: parseFloat(getComputedStyle(document.body).paddingBottom) };
  });

for (const [w, h] of [[375, 812], [360, 800]] as const) {
  test(`first visit at ${w}x${h}: the first evidence card is fully above the consent bar`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto(BOPAL, { waitUntil: "networkidle" });
    await expect(page.locator("#consent")).toBeVisible();
    const m = await rects(page);
    expect(m.chip!.bottom, `chip bottom ${m.chip!.bottom} vs bar top ${m.bar!.top}`).toBeLessThanOrEqual(m.bar!.top);
    await page.screenshot({ path: `qa-shots/final3/bopal-first-visit-${w}.png` });
  });
}

test("first visit at 360x640: the bar reserves its own height, so the first card and the footer scroll fully clear of it", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto(BOPAL, { waitUntil: "networkidle" });
  const m = await rects(page);
  expect(m.padBottom, "body reserves the bar's height").toBeGreaterThanOrEqual(m.bar!.h - 1);
  await page.locator(".chip").first().scrollIntoViewIfNeeded();
  await page.evaluate(() => scrollTo(0, document.querySelector(".chip")!.getBoundingClientRect().top + scrollY - 80));
  const c = await rects(page);
  expect(c.chip!.bottom, "first card clears the bar after one scroll").toBeLessThanOrEqual(c.bar!.top);
  await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
  const end = await page.evaluate(() => ({ foot: document.querySelector("footer.footer")!.getBoundingClientRect().bottom, bar: document.getElementById("consent")!.getBoundingClientRect().top }));
  expect(end.foot, "the footer ends above the bar at the bottom of the page").toBeLessThanOrEqual(end.bar + 0.5);
  await page.screenshot({ path: "qa-shots/final3/bopal-first-visit-360-end.png" });
});

test("once a choice is made the reserved space is released", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto(BOPAL, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Reject" }).click();
  await expect.poll(async () => (await rects(page)).padBottom).toBe(0);
});
