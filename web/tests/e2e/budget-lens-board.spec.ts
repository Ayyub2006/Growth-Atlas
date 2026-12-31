import { expect, test } from "@playwright/test";

// The board Budget Lens (release 3). Replaces the old-component budget-lens.spec cases that the generated board never
// rendered (live triage 2026-11-26): typed budget, type switch, same budget across this area and two others.
const BOPAL = "/gujarat/ahmedabad/bopal";

test.beforeEach(async ({ page }) => {
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.locator('[data-consent="reject"]').click(); // the bar is fixed over the bottom; this flow is past it
});

test("typing 100 commits 1 crore, asks for 10000000, and the label and slider follow", async ({ page }) => {
  const req = page.waitForRequest((r) => r.url().includes("/budget-lens?") && r.url().includes("budget_inr=10000000"));
  await page.locator("#lens-typed").fill("100");
  await page.locator("#lens-typed").press("Enter");
  expect((await req).url()).toContain("areas=bopal,");
  await expect(page.locator('label[for="b"]')).toContainText("1 crore");
  await expect(page.locator("#b")).toHaveValue("100");
});

test("an invalid draft is never sent and the committed amount comes back on blur", async ({ page }) => {
  let sent = 0;
  page.on("request", (r) => { if (r.url().includes("/budget-lens?")) sent++; });
  await page.locator("#lens-typed").fill("12abc");
  await page.locator("#lens-typed").blur();
  await page.waitForTimeout(600);
  expect(sent).toBe(0);
  await expect(page.locator("#lens-typed")).toHaveValue("75");
});

test("out-of-range values clamp to the lens range and crore input works", async ({ page }) => {
  await page.locator("#lens-typed").fill("1.5 cr");
  await page.locator("#lens-typed").press("Enter");
  await expect(page.locator("#lens-typed")).toHaveValue("150");
  await page.locator("#lens-typed").fill("900");
  await page.locator("#lens-typed").blur();
  await expect(page.locator("#lens-typed")).toHaveValue("200");
});

test("only types with evidence can be chosen; switching sends that type", async ({ page }) => {
  const group = page.getByRole("group", { name: "Property type" });
  await expect(group.getByRole("button", { name: "Flat" })).toHaveAttribute("aria-pressed", "true");
  const house = group.getByRole("button", { name: /^House/ });
  if (await house.isDisabled()) { await expect(house).toContainText("no data yet"); return; }
  const req = page.waitForRequest((r) => r.url().includes("/budget-lens?") && r.url().includes("type=house"));
  await house.click();
  await req;
  await expect(house).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("table caption", { hasText: "across areas" })).toContainText("house");
});

test("the comparison shows this area first and two others, carpet and super built-up apart", async ({ page }) => {
  const table = page.locator("table", { has: page.locator("caption", { hasText: "across areas" }) });
  await expect(table.locator("tbody tr")).toHaveCount(3);
  await expect(table.locator("tbody tr").first()).toContainText("Bopal (this area)");
  await expect(table.locator("thead")).toContainText("Carpet");
  await expect(table.locator("thead")).toContainText("Super built-up");
});

test("phone: the lens controls fit 360px and sponsor spaces are not links or buttons", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(BOPAL, { waitUntil: "load" });
  await page.locator("#lens-typed").scrollIntoViewIfNeeded();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  const box = await page.locator("#lens-typed").boundingBox();
  expect(box!.height).toBeGreaterThanOrEqual(44);
  const clickableAds = await page.locator('aside[aria-label="Advertisement"]').evaluateAll((as) =>
    as.filter((a) => a.querySelector("a, button, [role=button], [onclick]") || a.closest("a")).length);
  expect(clickableAds, "no sponsor placeholder is clickable before inventory exists").toBe(0);
  await ctx.close();
});

test("a failed lens request exits loading, says so, and never labels old rows with the new budget", async ({ page }) => {
  await page.route("**/api/v1/budget-lens?**", (r) => r.abort("failed"));
  await page.locator("#lens-typed").fill("100");
  await page.locator("#lens-typed").press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "could not be loaded" })).toBeVisible({ timeout: 5000 });
  await expect(page.locator("table[aria-busy=true]")).toHaveCount(0);
  await expect(page.locator("table caption", { hasText: "1 crore" })).toHaveCount(0);
  await page.unroute("**/api/v1/budget-lens?**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("table caption", { hasText: "1 crore" })).toBeVisible({ timeout: 5000 });
});

test("while a slower answer is pending, the size boxes never show the old budget's sizes under the new label", async ({ page }) => {
  // the carpet box: the span "By carpet area" and its sibling figure, inside the same small div
  const carpet = page.locator("span", { hasText: /^By carpet area$/ }).locator("xpath=..").locator(".b-h").first();
  const before = (await carpet.textContent()) ?? "";
  expect(before).toMatch(/\d/);
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  await page.route("**/api/v1/budget-lens?**", async (route) => { await held; await route.continue(); });
  await page.locator("#lens-typed").fill("100");
  await page.locator("#lens-typed").press("Enter");
  await expect(page.locator('label[for="b"]')).toContainText("1 crore");
  await expect(carpet).toContainText("…");            // held: no old numbers under the 1 crore label
  await expect(page.locator("table caption", { hasText: "updating" })).toBeVisible();
  release();
  await expect(carpet).toContainText(/\d/, { timeout: 5000 });
  await expect(page.locator("table caption", { hasText: "1 crore" })).toBeVisible();
});

// Range-only copy on the per-measure lens tables (the card grid was replaced in 6ba018c; budget-lens.spec.ts was retired with it): an area whose area measure is not
// stated shows a broad range labelled indicative, never one number, never a listing source, never the words "unknown" or "not specified".
test("an area with no stated area measure shows a broad indicative range, with no listing source named", async ({ page }) => {
  const box = page.locator("#budget");
  await box.scrollIntoViewIfNeeded();
  await expect(box.getByText("Likely sizes from typical asking prices per square foot, not quotes.")).toBeVisible();
  await expect(box).toContainText(/\d[\d,]*[–-]\d[\d,]*, measure not stated \(indicative\)/); // a range, never one number
  await expect(box).not.toContainText(/unknown|not specified|famil/i);
  await expect(box).not.toContainText(/magicbricks|99acres|housing\.com|nobroker|square ?yards|source [a-d]/i);
});
