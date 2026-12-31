import { expect, test } from "@playwright/test";

const BOPAL = { type: "locality", name: "Bopal", url: "/gujarat/ahmedabad/bopal" };
const input = (p: import("@playwright/test").Page) => p.getByLabel("Search an area");

// The search box must never show answers for an older query, and Enter must work without waiting for suggestions.
test.describe("area search", () => {
  test.use({ viewport: { width: 390, height: 800 } });

  test("a slow answer for an older query never replaces the newer suggestions", async ({ page }) => {
    await page.route("**/api/v1/search?q=*", async (route) => {
      const q = new URL(route.request().url()).searchParams.get("q");
      if (q === "Bo") await new Promise((r) => setTimeout(r, 900));
      await route.fulfill({ json: { results: q === "Bo" ? [{ type: "locality", name: "Bo-stale", url: "/x" }] : [BOPAL] } });
    });
    await page.goto("/privacy");
    await input(page).pressSequentially("Bo", { delay: 0 });
    await page.waitForTimeout(250); // the debounced "Bo" lookup is now in flight and slow
    await input(page).pressSequentially("pal", { delay: 0 });
    await page.waitForTimeout(1400);
    const options = await page.locator("datalist option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value));
    expect(options).toEqual(["Bopal"]);
  });

  test("Enter goes to the place even before suggestions have arrived", async ({ page }) => {
    await page.route("**/api/v1/search?q=*", async (route) => {
      await new Promise((r) => setTimeout(r, 600));
      await route.fulfill({ json: { results: [BOPAL] } });
    });
    await page.goto("/privacy");
    await input(page).fill("Bopal");
    await input(page).press("Enter");
    await expect(page).toHaveURL(/\/gujarat\/ahmedabad\/bopal$/);
  });

  test("Enter with no match says so and stays on the page", async ({ page }) => {
    await page.route("**/api/v1/search?q=*", (route) => route.fulfill({ json: { results: [] } }));
    await page.goto("/privacy");
    await input(page).fill("Nowhereville");
    await input(page).press("Enter");
    await expect(page.getByRole("status").filter({ hasText: "No area found" })).toBeVisible();
    await expect(page).toHaveURL(/\/privacy$/);
  });

  for (const [name, handler] of [
    ["a 503", (r: import("@playwright/test").Route) => r.fulfill({ status: 503, body: "down" })],
    ["a network failure", (r: import("@playwright/test").Route) => r.abort("internetdisconnected")],
    ["a malformed body", (r: import("@playwright/test").Route) => r.fulfill({ status: 200, contentType: "application/json", body: "{not json" })],
  ] as const) {
    test(`Enter during ${name} says search is unavailable, not that the area is missing, and retries`, async ({ page }) => {
      let up = false;
      await page.route("**/api/v1/search?q=*", (route) => (up ? route.fulfill({ json: { results: [BOPAL] } }) : handler(route)));
      await page.goto("/privacy");
      await input(page).fill("Bopal");
      await input(page).press("Enter");
      await expect(page.getByRole("status").filter({ hasText: "Search is temporarily unavailable; try again" })).toBeVisible();
      await expect(page.getByRole("status").filter({ hasText: "No area found" })).toHaveCount(0);
      await expect(page).toHaveURL(/\/privacy$/);
      await expect(input(page)).toHaveValue("Bopal");
      up = true; // the retry works once search is back
      await input(page).press("Enter");
      await expect(page).toHaveURL(/\/gujarat\/ahmedabad\/bopal$/);
    });
  }

  test("a state and a city with the same name get distinct options and each is reachable", async ({ page }) => {
    await page.route("**/api/v1/search?q=*", (route) => route.fulfill({ json: { results: [{ type: "state", name: "Delhi", url: "/delhi" }, { type: "city", name: "Delhi", url: "/delhi/delhi" }] } }));
    await page.goto("/privacy");
    await input(page).fill("Delhi");
    await expect.poll(() => page.locator("datalist option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value))).toEqual(["Delhi (state)", "Delhi (city)"]);
    await input(page).fill("Delhi (city)"); // choosing the city option
    await expect(page).toHaveURL(/\/delhi\/delhi$/);
    await page.goto("/privacy");
    await input(page).fill("Delhi");
    await input(page).press("Enter"); // the bare name goes to the broadest match
    await expect(page).toHaveURL(/\/delhi$/);
  });

  test("one character does not search or navigate", async ({ page }) => {
    let calls = 0;
    await page.route("**/api/v1/search?q=*", (route) => { calls++; return route.fulfill({ json: { results: [BOPAL] } }); });
    await page.goto("/privacy");
    await input(page).fill("B");
    await input(page).press("Enter");
    await page.waitForTimeout(500);
    expect(calls).toBe(0);
    await expect(page).toHaveURL(/\/privacy$/);
  });
});
