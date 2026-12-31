import { expect, test } from "@playwright/test";

// A state without district data must show ITS OWN cities, never Gujarat's districts, GujRERA counts or Ahmedabad's figures.
for (const path of ["/maharashtra", "/delhi"]) {
  test(`${path} is a lean list of its own cities with no Gujarat content`, async ({ page }) => {
    await page.goto(path);
    const main = await page.locator("main").innerText();
    expect(main).not.toMatch(/GujRERA|Ahmedabad|Gujarat|Districts and map|future declared/);
    expect(main).not.toMatch(/leads|top gainer|, over the year\s*\n?\s*NHB/i); // no cross-source "top gainer" claim
    const rows = await page.locator("#cities li").allInnerTexts();
    for (const r of rows) expect(r, "each row names its own measure and period").toMatch(/\((RBI|NHB RESIDEX), /);
    const names = await page.locator("#cities li strong").allInnerTexts();
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b))); // alphabetical, not a mixed ranking
    const links = page.locator("#cities a");
    expect(await links.count()).toBeGreaterThan(0);
    for (const href of await links.evaluateAll((els) => els.map((e) => e.getAttribute("href")!))) expect(href.startsWith(`${path}/`), href).toBe(true);
  });
}

test("every city linked from a non-Gujarat state page opens", async ({ page, request }) => {
  await page.goto("/maharashtra");
  const hrefs = await page.locator("#cities a").evaluateAll((els) => els.map((e) => e.getAttribute("href")!));
  for (const h of hrefs) expect((await request.get(h)).status(), h).toBe(200);
});

test("Gujarat keeps its district page", async ({ page }) => {
  await page.goto("/gujarat");
  await expect(page.locator("main")).toContainText("GujRERA");
});

test("an index-only city page offers onward links to its state's cities and the India map", async ({ page }) => {
  await page.goto("/maharashtra/mumbai");
  const next = page.getByRole("navigation", { name: "Where to next" });
  await expect(next.getByRole("link", { name: /Compare Maharashtra cities/ })).toHaveAttribute("href", "/maharashtra#cities");
  await expect(next.getByRole("link", { name: "India map" })).toHaveAttribute("href", "/#explore");
  await next.getByRole("link", { name: /Compare Maharashtra cities/ }).click();
  await expect(page).toHaveURL(/\/maharashtra#cities$/);
});
