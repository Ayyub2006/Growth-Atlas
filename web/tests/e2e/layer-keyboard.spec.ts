import { expect, test } from "@playwright/test";

// The map-layer controls promise a radio group, so they must behave like one (WAI-ARIA APG): a single Tab stop on the checked
// option, Arrow keys move and select (wrapping), and Tab leaves the group.
/** Waits for the lazy map to reach a CONCRETE end state (drawn: `.map[data-ready]`, or the fallback panel) and fails loudly if it never does. */
async function mapSettled(page: import("@playwright/test").Page, card = "[data-india-map]") {
  await page.waitForSelector(`${card} .map[data-ready="1"], ${card} .mapdown`, { timeout: 30_000 });
  await page.waitForTimeout(150); // let React commit the swap (preview and Load button out, map controls in)
}

// ERR-010: the "Map layer" radio group lives in IndiaExplorer/GujaratExplorer, which no public route renders since the board
// redesign (/india 308 -> /, /gujarat renders the State board). Skipped, not deleted: re-enable if an explorer is routed again.
for (const [route, first] of [["/", "Index growth"], ["/gujarat", "Projects"]] as const) {
  test.skip(`${route}: the map layer radio group is keyboard-operable`, async ({ page }) => {
    await page.goto(route);
    const group = page.getByRole("radiogroup", { name: "Map layer" });
    await group.scrollIntoViewIfNeeded();
    const radios = group.getByRole("radio");
    const n = await radios.count();
    expect(n).toBe(3);
    await expect(radios.first()).toHaveAttribute("aria-checked", "true");
    await expect(radios.first()).toContainText(first);

    // one Tab stop: only the checked radio is tabbable
    expect(await radios.evaluateAll((els) => els.map((e) => (e as HTMLElement).tabIndex))).toEqual([0, -1, -1]);

    await radios.first().focus();
    await page.keyboard.press("ArrowRight"); // moves AND selects
    await expect(radios.nth(1)).toHaveAttribute("aria-checked", "true");
    await expect(radios.nth(1)).toBeFocused();
    expect(await radios.evaluateAll((els) => els.map((e) => (e as HTMLElement).tabIndex))).toEqual([-1, 0, -1]);

    await page.keyboard.press("ArrowLeft");
    await expect(radios.first()).toBeFocused();
    await page.keyboard.press("ArrowLeft"); // wraps to the last
    await expect(radios.nth(n - 1)).toHaveAttribute("aria-checked", "true");
    await expect(radios.nth(n - 1)).toBeFocused();
    await page.keyboard.press("Home");
    await expect(radios.first()).toBeFocused();
    await page.keyboard.press("End");
    await expect(radios.nth(n - 1)).toBeFocused();

    // The interactive map wakes on the first key press and swaps in later, changing the tab stops after this group: wait until it has.
    await mapSettled(page);
    await page.keyboard.press("Tab"); // leaves the group in one step
    expect(await group.evaluate((g) => g.contains(document.activeElement))).toBe(false);
    await page.keyboard.press("Shift+Tab"); // and comes back to the checked option, not the first
    await expect(radios.nth(n - 1)).toBeFocused();
  });
}

// r14: the home map switch shows RERA by default; the price-index coverage map is one radio away. Both views keep the hand-off.
const VIEWS = [["RERA (default)", "[data-rera-map]", null], ["price-index coverage", "[data-india-map]", "Price-index market coverage"]] as const;
/** Holds IntersectionObserver: callbacks are stored and fired only by releaseLazyLoad(), after the Load button has focus.
 *  MapView loads on `near && go`; `go` is set by ANY interaction (the radio click too), so an unheld observer firing as the
 *  near-top panel appears raced the focus step. Now the swap happens only after focus, on a real intersecting entry. */
async function holdLazyLoad(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    const held: [IntersectionObserverCallback, Element[]][] = [];
    (window as unknown as { __releaseIO: () => void }).__releaseIO = () => held.forEach(([cb, els]) => cb(els.map((target) => ({ target, isIntersecting: true, intersectionRatio: 1, boundingClientRect: target.getBoundingClientRect() })) as unknown as IntersectionObserverEntry[], {} as IntersectionObserver));
    window.IntersectionObserver = class {
      private rec: [IntersectionObserverCallback, Element[]];
      constructor(cb: IntersectionObserverCallback) { this.rec = [cb, []]; held.push(this.rec); }
      observe(el: Element) { this.rec[1].push(el); }
      unobserve() {} disconnect() { this.rec[1] = []; } takeRecords() { return []; }
    } as unknown as typeof IntersectionObserver;
  });
}
const releaseLazyLoad = (page: import("@playwright/test").Page) => page.evaluate(() => (window as unknown as { __releaseIO: () => void }).__releaseIO());
async function pick(page: import("@playwright/test").Page, radio: string | null) {
  if (radio) await page.locator("label", { has: page.getByRole("radio", { name: radio }) }).click();
}

// A keyboard user on "Load interactive map" must not be thrown back to the page top when the map replaces that button.
for (const [view, card, radio] of VIEWS) {
  test(`/ ${view}: keyboard focus on the Load button moves into the map when the map replaces it`, async ({ page }) => {
    await holdLazyLoad(page);
    await page.goto("/");
    await pick(page, radio);
    const load = page.locator(card).getByRole("button", { name: "Load interactive map" });
    await load.scrollIntoViewIfNeeded();
    await load.focus();
    await expect(load, "the Load button owns focus before the swap").toBeFocused();
    await releaseLazyLoad(page); // the map is now "near"
    await page.keyboard.press("Shift"); // any key wakes the lazy map; the button is then replaced by the map
    await mapSettled(page, card);
    await expect(load).toHaveCount(0); // it really was replaced
    const where = await page.evaluate(() => { const a = document.activeElement; return { body: a === document.body, inMap: !!a?.closest(".mapbox") }; });
    expect(where.body, "focus must not fall back to the page top").toBe(false);
    expect(where.inMap, "focus moved into the map area").toBe(true);
  });

  // The same hand-off when the map cannot start (no WebGL): focus lands on the "Map unavailable" notice, not the page top.
  test(`/ ${view}: keyboard focus on the Load button moves to the unavailable notice when the map cannot start`, async ({ page }) => {
    await page.addInitScript(() => {
      const orig = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...rest: unknown[]) { return /webgl/i.test(type) ? null : (orig as (...a: unknown[]) => unknown).call(this, type, ...rest); } as typeof orig;
    });
    await holdLazyLoad(page);
    await page.goto("/");
    await pick(page, radio);
    const load = page.locator(card).getByRole("button", { name: "Load interactive map" });
    await load.scrollIntoViewIfNeeded();
    await load.focus();
    await expect(load).toBeFocused();
    await releaseLazyLoad(page);
    await page.keyboard.press("Shift");
    await page.waitForSelector(`${card} .mapdown`, { timeout: 30_000 });
    await expect(load).toHaveCount(0);
    await expect(page.locator(`${card} .mapdown`)).toBeFocused();
  });
}
