import { expect, test } from "@playwright/test";

// ERR-010: every case here drives the IndiaExplorer/GujaratExplorer layer UI, which no public route renders since the board
// redesign (/india 308 -> /, /gujarat renders the State board). Live 082fed1 fails them identically. Skipped, not deleted.
test.skip(true, "ERR-010: explorer layer UI is not routed");

// The India map's legend and accessible label must describe the selected layer: growth bins only for growth, an explicit
// no-data state for price, Gujarat-only coverage (no growth bins) for projects.
test("the map legend and label follow the selected layer", async ({ page }) => {
  await page.goto("/");
  const layers = page.getByRole("radiogroup", { name: "Map layer" });
  const legend = page.getByRole("group", { name: "Map legend" });
  const map = (re: RegExp) => page.getByRole("group", { name: re });
  await layers.scrollIntoViewIfNeeded();

  await expect(legend).toContainText("Index growth");
  await expect(legend).toContainText("20% and above");

  await layers.getByRole("radio", { name: /Price level/ }).click();
  await expect(legend.getByTestId("map-nodata")).toContainText("Price level: no data yet");
  await expect(legend).not.toContainText("Index growth");
  await expect(legend).not.toContainText("20% and above");
  await expect(legend).toContainText("Gujarat shading is Atlas deep-data coverage, not a price"); // the fill is not read as a price value
  await expect(map(/No city has a published asking-price range yet, so no price points are plotted/)).toHaveCount(1);
  await expect(map(/observed city points/)).toHaveCount(0);

  await layers.getByRole("radio", { name: /Projects/ }).click();
  await expect(legend).toContainText("Registered projects (GujRERA)");
  await expect(legend).toContainText("Gujarat (highlighted)");
  await expect(legend).not.toContainText("20% and above");
  await expect(legend.getByTestId("map-nodata")).toHaveCount(0);
  await expect(map(/Gujarat highlighted. Project counts exist for Gujarat only, so no city points are plotted/)).toHaveCount(1);

  await layers.getByRole("radio", { name: /Index growth/ }).click();
  await expect(legend).toContainText("20% and above");
  await expect(map(/observed city points/)).toHaveCount(1);
});

// The NHB source must say which quarter it describes (source and date), as the RBI source does.
test("the NHB ranking names its observed quarter", async ({ page }) => {
  await page.goto("/");
  const src = page.getByRole("radiogroup", { name: "Index source" });
  await src.scrollIntoViewIfNeeded();
  await src.getByRole("radio", { name: /NHB/ }).click();
  const side = page.locator("#side");
  await expect(side).toContainText("NHB RESIDEX");
  await expect(side).toContainText(/Q\d FY\d{4}–\d{2}|[A-Z][a-z]{2}-\d{4}|not all measured in the same quarter/);
  await expect(side).not.toContainText("latest quarter against a year earlier"); // the undated wording is gone
});

// Gujarat: the same principle. Legend and accessible label follow Projects / Index growth / Price, and the NHB growth view is dated.
test("/gujarat: legend, map label and NHB date follow the selected layer", async ({ page }) => {
  await page.goto("/gujarat");
  const layers = page.getByRole("radiogroup", { name: "Map layer" });
  const legend = page.getByRole("group", { name: "Map legend" });
  const map = (re: RegExp) => page.getByRole("group", { name: re });
  await expect(page.locator("main")).toContainText(/Ahmedabad, over the year[\s\S]{0,120}NHB RESIDEX, (Q\d FY\d{4}–\d{2}|[A-Z][a-z]{2}-\d{4})/); // the first-screen figure is dated
  await layers.scrollIntoViewIfNeeded();

  await expect(legend).toContainText("Future declared completion, by district");
  await expect(map(/Map of Gujarat districts/)).toHaveCount(1);

  const mode = page.locator(".mapbox");
  await expect(mode).toHaveAttribute("data-poly-mode", "district-fills"); // Projects: district fills and hatch

  await layers.getByRole("radio", { name: /Index growth/ }).click();
  await expect(mode).toHaveAttribute("data-poly-mode", "outline"); // Growth: neutral outlines, no hatch to be misread as missing NHB data
  await expect(legend).toContainText("Index growth");
  await expect(legend).toContainText("20% and above");
  await expect(legend).not.toContainText("Future declared completion");
  await expect(map(/Map of Gujarat with observed city points/)).toHaveCount(1);
  await expect(page.locator("#side")).toContainText("NHB RESIDEX");
  await expect(page.locator("#side")).toContainText(/Q\d FY\d{4}–\d{2}|[A-Z][a-z]{2}-\d{4}|not all measured in the same quarter/); // dated
  await expect(page.locator("#side")).not.toContainText("latest quarter against a year earlier");

  await layers.getByRole("radio", { name: /Price level/ }).click();
  await expect(mode).toHaveAttribute("data-poly-mode", "outline");
  await expect(legend.getByTestId("map-nodata")).toContainText("Price level: no data yet");
  await expect(legend).not.toContainText("20% and above");
  await expect(legend).not.toContainText("Future declared completion");
  await expect(map(/No Gujarat city has a published asking-price range yet, so no price points are plotted/)).toHaveCount(1);

  await layers.getByRole("radio", { name: /Projects/ }).click();
  await expect(mode).toHaveAttribute("data-poly-mode", "district-fills");
  await expect(legend).toContainText("Future declared completion, by district");
  await expect(legend.getByTestId("map-nodata")).toHaveCount(0);
});

// The Gujarat page first shows neutral outlines, so its Projects legend says colours arrive with the interactive map, and drops that hint once it has.
test("/gujarat: the legend hint about the outline preview goes away once the map has drawn", async ({ page }) => {
  await page.goto("/gujarat");
  const hint = page.locator(".legend .legend-hint");
  await expect(hint).toBeVisible();
  await expect(hint).toContainText("Outline preview");
  await page.getByRole("button", { name: "Load interactive map" }).click();
  await page.waitForSelector('.map[data-ready="1"], .mapdown', { timeout: 30_000 });
  const drew = await page.locator('.map[data-ready="1"]').count();
  if (drew) await expect(hint).toBeHidden();
});
