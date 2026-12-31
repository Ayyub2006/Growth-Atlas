import { expect, test, type Page } from "@playwright/test";
import { CONSENT_SUMMARY, DNT_COPY, NO_CONSENT_STORED } from "../../lib/consent-copy";

const KEY = "ra-consent";
const bar = (p: Page) => p.getByRole("region", { name: "Privacy choices" });
const stored = (p: Page) => p.evaluate((k) => JSON.parse(localStorage.getItem(k) ?? "null"), KEY);

for (const width of [360, 1440]) {
  test.describe(`consent bar at ${width}px`, () => {
    test.use({ viewport: { width, height: 800 } });

    test("first visit: Accept, Reject and Manage are the same element, class and size; nothing is ticked", async ({ page, context }) => {
      await page.goto("/gujarat/ahmedabad/bopal");
      await expect(bar(page)).toBeVisible();
      const names = ["Accept", "Reject", "Manage"];
      const info = [];
      for (const n of names) {
        const b = bar(page).getByRole("button", { name: n, exact: true });
        await expect(b).toBeVisible();
        const box = (await b.boundingBox())!;
        info.push({ tag: await b.evaluate((e) => e.tagName), cls: await b.getAttribute("class"), w: Math.round(box.width), h: Math.round(box.height), bg: await b.evaluate((e) => getComputedStyle(e).backgroundColor) });
      }
      expect(new Set(info.map((i) => i.tag)).size).toBe(1);
      expect(new Set(info.map((i) => i.cls)).size).toBe(1);
      expect(new Set(info.map((i) => i.bg)).size).toBe(1);
      expect(new Set(info.map((i) => i.h)).size).toBe(1);
      expect(Math.max(...info.map((i) => i.w)) - Math.min(...info.map((i) => i.w))).toBeLessThanOrEqual(1);
      expect(info[0].h).toBeGreaterThanOrEqual(44);
      // no persistent cookie, and no stored choice, before the visitor chooses
      expect(await context.cookies()).toEqual([]);
      expect(await stored(page)).toBeNull();
      expect(await page.locator("dialog, [aria-modal=true]").count()).toBe(0);
    });

    test("Manage opens the purposes, all unticked; saving none stores no purpose", async ({ page, context }) => {
      await page.goto("/");
      await bar(page).getByRole("button", { name: "Manage", exact: true }).click();
      const boxes = bar(page).getByRole("checkbox");
      expect(await boxes.count()).toBeGreaterThanOrEqual(2);
      for (let i = 0; i < (await boxes.count()); i++) await expect(boxes.nth(i)).not.toBeChecked();
      await bar(page).getByRole("button", { name: "Save my choices" }).click();
      await expect(bar(page)).toBeHidden();
      const r = await stored(page);
      expect(Object.values(r.purposes)).toEqual([false, false]);
      expect(await context.cookies()).toEqual([]);
    });

    test("Accept is remembered for 12 months, never asks again, and a new notice version asks again", async ({ page, context }) => {
      await page.goto("/");
      await bar(page).getByRole("button", { name: "Accept", exact: true }).click();
      await expect(bar(page)).toBeHidden();
      const r = await stored(page);
      expect(r.choice).toBe("accept");
      expect(Object.values(r.purposes)).toEqual([true, true]);
      const days = (r.exp - r.t) / 864e5;
      expect(days).toBeGreaterThanOrEqual(364);
      expect(days).toBeLessThanOrEqual(366);
      expect(await context.cookies(), "even after consent the bar sets no cookie itself").toEqual([]);
      await page.reload();
      await expect(bar(page)).toBeHidden();
      await page.evaluate((k) => { const v = JSON.parse(localStorage.getItem(k)!); v.v = "older-version"; localStorage.setItem(k, JSON.stringify(v)); }, KEY);
      await page.reload();
      await expect(bar(page)).toBeVisible();
      await page.evaluate((k) => { const v = { v: "x", exp: Date.now() - 1 }; localStorage.setItem(k, JSON.stringify(v)); }, KEY);
      await page.reload();
      await expect(bar(page)).toBeVisible();
    });

    test("footer Privacy choices reopens the panel with the current state; Reject withdraws", async ({ page }) => {
      await page.goto("/");
      await bar(page).getByRole("button", { name: "Accept", exact: true }).click();
      await page.getByRole("button", { name: "Privacy choices" }).click();
      await expect(bar(page)).toBeVisible();
      await expect(bar(page).getByRole("checkbox").first()).toBeChecked();
      await bar(page).getByRole("button", { name: "Reject", exact: true }).click();
      await expect(bar(page)).toBeHidden();
      const r = await stored(page);
      expect(r.choice).toBe("reject");
      expect(Object.values(r.purposes)).toEqual([false, false]);
    });

    test("the choice is announced on window for the analytics backend", async ({ page }) => {
      await page.goto("/");
      await page.evaluate(() => { (window as unknown as { __c: unknown[] }).__c = []; addEventListener("atlas:consent", (e) => (window as unknown as { __c: unknown[] }).__c.push((e as CustomEvent).detail)); });
      await bar(page).getByRole("button", { name: "Reject", exact: true }).click();
      const got = await page.evaluate(() => (window as unknown as { __c: { choice: string }[] }).__c);
      expect(got.map((g) => g.choice)).toEqual(["reject"]);
    });

    test("keyboard: Tab reaches Accept, Reject and Manage; Escape closes the panel", async ({ page }) => {
      await page.goto("/");
      await bar(page).getByRole("button", { name: "Accept", exact: true }).focus();
      await page.keyboard.press("Tab");
      await expect(bar(page).getByRole("button", { name: "Reject", exact: true })).toBeFocused();
      await page.keyboard.press("Tab");
      await expect(bar(page).getByRole("button", { name: "Manage", exact: true })).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(bar(page).getByRole("checkbox").first()).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(bar(page).getByRole("checkbox").first()).toBeHidden();
    });

    test("showing, expanding and dismissing the bar causes no layout shift", async ({ page }) => {
      await page.addInitScript(() => {
        (window as unknown as { __cls: number }).__cls = 0;
        new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!e.hadRecentInput) (window as unknown as { __cls: number }).__cls += e.value; }).observe({ type: "layout-shift", buffered: true });
      });
      await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
      await page.waitForTimeout(800);
      await bar(page).getByRole("button", { name: "Manage", exact: true }).click();
      await page.waitForTimeout(300);
      await bar(page).getByRole("button", { name: "Accept", exact: true }).click();
      await page.waitForTimeout(500);
      // the page itself has a 0.0003 baseline (a text node); the bar must add nothing measurable
      expect(await page.evaluate(() => (window as unknown as { __cls: number }).__cls)).toBeLessThan(0.005);
    });
  });
}

test("returning visitors never see the bar flash: it is hidden in the first paint", async ({ page }) => {
  await page.addInitScript(([k]) => { localStorage.setItem(k, JSON.stringify({ v: "2026-11-25-draft-2", t: Date.now(), exp: Date.now() + 864e5, choice: "reject", purposes: {} })); }, [KEY]);
  await page.goto("/");
  expect(await page.evaluate(() => document.documentElement.dataset.consent)).toBe("set");
  await expect(page.getByRole("region", { name: "Privacy choices" })).toBeHidden();
});

test("privacy, terms and cookie pages exist and carry the draft notice", async ({ page }) => {
  for (const [path, h1] of [["/privacy", "Privacy notice"], ["/terms", "Terms"], ["/cookies", "Cookie list"]] as const) {
    const res = await page.goto(path);
    expect(res!.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1, name: h1 })).toBeVisible();
    await expect(page.getByText("DRAFT, pending legal review")).toBeVisible();
  }
  await page.goto("/privacy");
  await expect(page.getByText("Grievance officer: to be named")).toBeVisible();
});

test("no page tells a visitor they will be emailed or notified (nothing can send yet)", async ({ page }) => {
  for (const path of ["/", "/gujarat", "/gujarat/ahmedabad", "/gujarat/ahmedabad/bopal", "/account/alerts", "/how-we-calculate", "/privacy", "/terms", "/cookies"]) {
    await page.goto(path);
    await page.waitForTimeout(path === "/gujarat/ahmedabad/bopal" ? 1500 : 0);
    const text = await page.locator("main").innerText();
    expect(text, path).not.toMatch(/we will email you|we.ll email you|get notified|will notify you/i);
  }
  await page.goto("/account/alerts");
  await expect(page.getByText("Area alerts are coming soon.")).toBeVisible();
  expect(await page.locator("main form, main input").count()).toBe(0);
});

test("the published text says what is recorded before a choice: the bar and the privacy page use the same sentences", async ({ page }) => {
  await page.goto("/privacy");
  const bar = page.getByRole("region", { name: "Privacy choices" });
  await expect(bar).toBeVisible();
  await expect(bar.locator(".consent-text")).toContainText(CONSENT_SUMMARY);
  for (const f of NO_CONSENT_STORED) await expect(page.locator("main")).toContainText(f.text);
  await expect(page.locator("main")).toContainText(DNT_COPY);
  await expect(page.getByRole("heading", { name: "What we record before you choose" })).toBeVisible();
  // withdrawal wording stays: rejecting or withdrawing stops the consent-only uses and deletes the visitor id
  await expect(page.locator("main")).toContainText("Rejecting or withdrawing stops the use described above on your next request, and deletes the visitor id.");
});
