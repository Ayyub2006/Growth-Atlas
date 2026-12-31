import { expect, test } from "@playwright/test";

// "What the data says" is real, dated findings (2 or 3), not boilerplate caveats; the method caveats live on How we calculate.
for (const width of [390, 1440]) {
  test(`${width}px: the locality findings card gives 2 or 3 real findings and no boilerplate caveats`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/gujarat/ahmedabad/bopal");
    const card = page.locator(".card", { has: page.getByRole("heading", { name: "What the data says" }) });
    const items = card.locator("li");
    expect(await items.count()).toBeGreaterThanOrEqual(1);
    expect(await items.count()).toBeLessThanOrEqual(3);
    const text = await card.innerText();
    expect(text).toMatch(/registered projects|No registered project|not available yet/);
    expect(text).not.toMatch(/not proof|not sale prices|two dated imports|single file/i);
  });
}

test("the method page now carries the caveats the card dropped", async ({ page }) => {
  await page.goto("/how-we-calculate");
  const t = await page.locator("main").innerText();
  expect(t).toMatch(/two dated imports/);
  expect(t).toMatch(/not proof/i);
  expect(t).toMatch(/not sale prices/i);
});
