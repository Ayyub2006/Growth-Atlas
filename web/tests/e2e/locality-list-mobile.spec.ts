import { expect, test } from "@playwright/test";

// The Ahmedabad locality list (80 rows) must not hide rows or columns on a phone: it pages with the page, every row shows Projects,
// Future completion, Price and Compare, and nothing makes the page scroll sideways. Desktop keeps its capped, scrolling table.
const ROUTE = "/gujarat/ahmedabad";
const rowsOf = (p: import("@playwright/test").Page) => p.locator("[data-explorer] tbody tr[data-key]");

for (const width of [360, 375]) {
  test.describe(`${width}px`, () => {
    test.use({ viewport: { width, height: 812 } });
    test("every row and column is reachable without sideways or nested scrolling", async ({ page }) => {
      await page.goto(ROUTE);
      const list = page.locator("[data-explorer] .scroller");
      await list.scrollIntoViewIfNeeded();
      const n = await rowsOf(page).count();
      expect(n).toBeGreaterThan(30);
      const m = await list.evaluate((e) => ({ o: getComputedStyle(e).overflowY, mh: getComputedStyle(e).maxHeight, sw: e.scrollWidth, cw: e.clientWidth, doc: document.documentElement.scrollWidth }));
      expect(m.o).toBe("visible"); // no nested vertical scroll box
      expect(m.mh).toBe("none");
      expect(m.sw).toBeLessThanOrEqual(m.cw + 1); // nothing hidden to the right
      expect(m.doc).toBeLessThanOrEqual(width); // and the page does not overflow
      const first = rowsOf(page).first();
      for (const label of ["Projects", "Future completion", "Price (₹/sqft)", "Compare"]) {
        const cell = first.locator("td").nth(["Projects", "Future completion", "Price (₹/sqft)", "Compare"].indexOf(label));
        await expect(cell).toBeVisible();
        const box = (await cell.boundingBox())!;
        expect(box.x + box.width).toBeLessThanOrEqual(width + 1); // inside the viewport horizontally
      }
      await rowsOf(page).last().scrollIntoViewIfNeeded();
      await expect(rowsOf(page).last()).toBeInViewport();
    });

    test("Compare works from a phone row by touch-sized control and keyboard", async ({ page }) => {
      await page.goto(ROUTE);
      const first = rowsOf(page).first();
      await first.scrollIntoViewIfNeeded();
      const box = first.getByRole("checkbox");
      await expect(box).toBeVisible();
      await box.check();
      await expect(page.locator("[data-tray]")).toContainText("Compare (1 of 3)");
      await box.focus();
      await page.keyboard.press("Space"); // keyboard toggles it back
      await expect(box).not.toBeChecked();
    });
  });
}

test.describe("375px search", () => {
  test.use({ viewport: { width: 375, height: 812 } });
  test("'No locality matches that search' shows only for a zero-result query", async ({ page }) => {
    await page.goto(ROUTE);
    const msg = page.getByText("No locality matches that search");
    const row = page.locator("[data-explorer] tbody tr[data-empty]");
    await page.locator("[data-explorer] .scroller").scrollIntoViewIfNeeded();
    await expect(rowsOf(page).first()).toBeVisible();
    await expect(row).toBeHidden(); // 80 rows match: the message must not be there
    await expect(msg).toBeHidden();
    expect(await row.evaluate((e) => getComputedStyle(e).display)).toBe("none");
    const q = page.getByLabel("Search localities");
    await q.fill("zzzz-no-such-place");
    await expect(msg).toBeVisible();
    await q.fill("");
    await expect(msg).toBeHidden(); // results are back
    await expect(rowsOf(page).first()).toBeVisible();
  });
});

test.describe("1440px", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test("the desktop table keeps its capped, scrolling box", async ({ page }) => {
    await page.goto(ROUTE);
    const m = await page.locator("[data-explorer] .scroller").evaluate((e) => ({ mh: getComputedStyle(e).maxHeight, o: getComputedStyle(e).overflowY, disp: getComputedStyle(e.querySelector("table")!).display }));
    expect(m.mh).toBe("520px");
    expect(m.o).toBe("auto");
    expect(m.disp).toBe("table");
  });
});
