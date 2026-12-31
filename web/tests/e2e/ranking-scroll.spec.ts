import { expect, test } from "@playwright/test";

// A long city ranking must never hide rows behind a nested scroll without a cue: narrow screens let the card grow with the page;
// wide screens scroll inside a labelled, keyboard-focusable region with a visible "more" cue.
const rows = (p: import("@playwright/test").Page) => p.locator("#side ol.rank li");

test.describe("narrow: the ranking grows with the page", () => {
  test.use({ viewport: { width: 375, height: 812 } });
  test("all rows are reachable by page scroll, with no inner scroll box", async ({ page }) => {
    await page.goto("/");
    const side = page.locator("#side");
    await side.scrollIntoViewIfNeeded();
    const n = await rows(page).count();
    expect(n).toBeGreaterThan(10);
    const m = await side.evaluate((e) => ({ s: e.scrollHeight, c: e.clientHeight, o: getComputedStyle(e).overflowY }));
    expect(m.s - m.c).toBeLessThanOrEqual(2); // nothing is clipped
    expect(m.o).toBe("visible");
    await expect(side).not.toHaveAttribute("role", "region");
    await rows(page).last().scrollIntoViewIfNeeded();
    await expect(rows(page).last()).toBeInViewport();
  });
});

test.describe("wide: a labelled, focusable scroll region with a visible cue", () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test("keyboard and cue", async ({ page }) => {
    await page.goto("/");
    const side = page.locator("#side");
    await side.scrollIntoViewIfNeeded();
    await expect(side).toHaveAttribute("role", "region"); // it does overflow: 18 rows in a capped card
    await expect(side).toHaveAttribute("aria-label", /Scroll to see all rows/);
    await expect(side).toHaveAttribute("tabindex", "0");
    await expect(side.getByText("Scroll for more")).toBeVisible();
    await side.focus();
    await page.keyboard.press("End"); // arrow/Page/End keys scroll the focused region
    await expect(rows(page).last()).toBeInViewport();
    await expect(side.getByText("Scroll for more")).toHaveCount(0); // at the end the cue goes away
    expect(await side.evaluate((e) => e.scrollTop)).toBeGreaterThan(0);
  });
});
