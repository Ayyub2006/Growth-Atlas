import { expect, test } from "@playwright/test";

const PATH = "/gujarat/ahmedabad";
const tray = (page: import("@playwright/test").Page) => page.locator("[data-tray]");

test("compare tray restores from ?compare=, drops invalid slugs and caps at 3", async ({ page }) => {
  await page.goto(`${PATH}?compare=bopal,not-a-place,shela,%3Cb%3E,south-bopal,gota`, { waitUntil: "load" });
  await expect(tray(page)).toBeVisible();
  await expect(tray(page).getByText("Compare (3 of 3)")).toBeVisible();
  await expect(tray(page).locator(".cmpgrid > div")).toHaveCount(3);
  await expect(page.locator('[data-tray] a:has-text("Bopal")').first()).toBeVisible();
  expect(page.url()).toContain("compare=bopal,shela,south-bopal");
  expect(page.url()).not.toContain("not-a-place");
  expect(await page.locator('tbody input[type=checkbox]:checked').count()).toBe(3);
});

test("selection round-trips through the URL and survives a reload", async ({ page }) => {
  await page.goto(PATH, { waitUntil: "load" });
  await page.getByLabel("Compare Bopal", { exact: true }).check();
  await page.getByLabel("Compare Shela", { exact: true }).check();
  await expect.poll(() => new URL(page.url()).searchParams.get("compare")).toBe("bopal,shela");
  await page.reload({ waitUntil: "load" });
  await expect(tray(page).getByText("Compare (2 of 3)")).toBeVisible();
  await expect(page.getByLabel("Compare Bopal", { exact: true })).toBeChecked();
  await page.getByRole("button", { name: "Clear" }).click();
  await expect.poll(() => new URL(page.url()).searchParams.has("compare")).toBe(false);
});

test("every row shows the GujRERA source and as-of beside the project count, and shows Tracking or a range for the price", async ({ page }) => {
  await page.goto(`${PATH}?compare=bopal,shela`, { waitUntil: "load" });
  const rows = tray(page).locator(".cmpgrid > div");
  await expect(rows).toHaveCount(2);
  for (let i = 0; i < 2; i++) {
    const text = (await rows.nth(i).textContent()) ?? "";
    expect(text).toMatch(/projects, not units/);
    expect(text).toMatch(/GujRERA, as of \d{1,2} \w{3} \d{4}/);
    // a price is either Tracking or a range (never both, never a single figure): the data decides which
    const tracking = text.includes("Tracking this area");
    const range = /₹\s?[\d,]+\s?[–-]\s?₹\s?[\d,]+/.test(text);
    expect(tracking !== range, "exactly one of Tracking or a range").toBe(true);
    expect(text.replace(/₹\s?[\d,]+\s?[–-]\s?₹\s?[\d,]+/g, "")).not.toMatch(/₹\s?\d/);
  }
});

test("Copy comparison link puts the shareable URL on the clipboard (or says why not)", async ({ browser }) => {
  const ctx = await browser.newContext({ permissions: ["clipboard-read", "clipboard-write"] });
  const page = await ctx.newPage();
  await page.goto(`${PATH}?compare=bopal,shela`, { waitUntil: "load" });
  await page.getByRole("button", { name: "Copy comparison link" }).click();
  await expect(page.getByRole("status").filter({ hasText: "copied" })).toBeVisible();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(new URL(copied).pathname).toBe(PATH);
  expect(new URL(copied).searchParams.get("compare")).toBe("bopal,shela");
  await ctx.close();
});

test("Copy comparison link falls back when the Clipboard API refuses", async ({ browser }) => {
  const ctx = await browser.newContext();
  await ctx.addInitScript(() => { navigator.clipboard.writeText = () => Promise.reject(new Error("denied")); });
  const page = await ctx.newPage();
  await page.goto(`${PATH}?compare=bopal`, { waitUntil: "load" });
  await page.locator("[data-copy]").click();
  await expect(page.locator("[data-note]")).toHaveText(/copied|Copy failed/);
  await ctx.close();
});
