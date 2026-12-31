import { expect, test, type Page } from "@playwright/test";

// React can recover from a hydration mismatch by client-rendering the whole document, which drops html attributes and
// orphans nodes that scripts touched before hydration. This forces that recovery (the text of a React-owned node, the page's
// <h1>, is changed in the HTML only, so server HTML and client render disagree) and checks the consent bar still works:
// visible, keyboard-operable, one event per choice.
const KEY = "ra-consent";
const bar = (p: Page) => p.getByRole("region", { name: "Privacy choices" });

async function recovered(page: Page, path: string) {
  await page.route(`**${path}`, async (route) => {
    if (route.request().resourceType() !== "document") return route.fallback();
    const res = await route.fetch();
    const html = (await res.text()).replace(/<h1>([^<]*)<\/h1>/, "<h1>$1 TAMPERED</h1>");
    await route.fulfill({ response: res, body: html });
  });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.goto(path);
  await page.waitForLoadState("load");
  // the changed text must really have caused a hydration recovery (error 418, 423 or 425), and the client render must have
  // corrected it, otherwise this test would pass without exercising the failure it exists for
  await expect.poll(() => errors.some((e) => /#418|#423|#425|Hydration/.test(e)), { timeout: 10_000, message: "React reported no hydration error" }).toBe(true);
  await expect(page.locator("h1")).not.toContainText("TAMPERED");
  return errors;
}

for (const width of [360, 1440]) {
  test.describe(`after a forced hydration recovery at ${width}px`, () => {
    test.use({ viewport: { width, height: 800 } });

    test("the bar is visible and Accept, Reject and Manage work by keyboard, one event per choice", async ({ page }) => {
      const errors = await recovered(page, "/privacy");
      await expect(bar(page)).toBeVisible({ timeout: 10_000 });
      expect(await page.evaluate(() => document.documentElement.dataset.consent)).toBe("ask");
      await page.evaluate(() => { (window as unknown as { __c: string[] }).__c = []; addEventListener("atlas:consent", (e) => (window as unknown as { __c: string[] }).__c.push((e as CustomEvent).detail.choice)); });
      await bar(page).getByRole("button", { name: "Accept", exact: true }).focus();
      await page.keyboard.press("Tab");
      await expect(bar(page).getByRole("button", { name: "Reject", exact: true })).toBeFocused();
      await page.keyboard.press("Tab");
      await expect(bar(page).getByRole("button", { name: "Manage", exact: true })).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(bar(page).getByRole("checkbox").first()).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(bar(page).getByRole("checkbox").first()).toBeHidden();
      await bar(page).getByRole("button", { name: "Reject", exact: true }).focus();
      await page.keyboard.press("Enter");
      await expect(bar(page)).toBeHidden();
      expect(await page.evaluate(() => (window as unknown as { __c: string[] }).__c)).toEqual(["reject"]);
      expect(JSON.parse((await page.evaluate((k) => localStorage.getItem(k), KEY))!).choice).toBe("reject");
      expect(errors.length).toBeGreaterThan(0); // the recovery was real (asserted in recovered())
    });

    test("Accept after recovery stores the choice once and announces it once", async ({ page }) => {
      await recovered(page, "/privacy");
      await expect(bar(page)).toBeVisible({ timeout: 10_000 });
      await page.evaluate(() => { (window as unknown as { __c: string[] }).__c = []; addEventListener("atlas:consent", (e) => (window as unknown as { __c: string[] }).__c.push((e as CustomEvent).detail.choice)); });
      await bar(page).getByRole("button", { name: "Accept", exact: true }).click();
      await expect(bar(page)).toBeHidden();
      expect(await page.evaluate(() => (window as unknown as { __c: string[] }).__c)).toEqual(["accept"]);
      expect(JSON.parse((await page.evaluate((k) => localStorage.getItem(k), KEY))!).choice).toBe("accept");
      await page.getByRole("button", { name: "Privacy choices" }).click(); // the footer link reopens it after recovery too
      await expect(bar(page)).toBeVisible();
    });

    test("a returning visitor does not see the bar after recovery either", async ({ page }) => {
      await page.addInitScript(([k]) => { localStorage.setItem(k, JSON.stringify({ v: "2026-11-25-draft-2", t: Date.now(), exp: Date.now() + 864e5, choice: "accept", purposes: {} })); }, [KEY]);
      await recovered(page, "/privacy");
      await page.waitForTimeout(800);
      expect(await page.evaluate(() => document.documentElement.dataset.consent)).toBe("set");
      await expect(bar(page)).toBeHidden();
    });
  });
}
