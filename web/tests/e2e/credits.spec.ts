import { expect, test } from "@playwright/test";

// docs/platform/GEO_SOURCES.md: the DB-IP City Lite licence (CC BY 4.0) requires this credit on the public Data credits page.
test("Data credits carries the DB-IP attribution with a link", async ({ page }) => {
  await page.goto("/data-credits");
  const link = page.getByRole("link", { name: "DB-IP.com" });
  await expect(link).toHaveAttribute("href", "https://db-ip.com");
  await expect(page.getByText("IP geolocation by DB-IP.com")).toBeVisible();
  await expect(page.locator("#ip-geolocation")).toContainText("CC BY 4.0"); // scoped: GeoNames is also CC BY 4.0
  // shipped boundaries name their source; the ward outlines carry the full CC BY-SA terms (credit, link, licence, changes)
  const wards = page.locator("#ahmedabad-ward-outlines");
  await expect(wards.getByRole("link", { name: "CC BY-SA 2.5 India" })).toHaveAttribute("href", "https://creativecommons.org/licenses/by-sa/2.5/in/");
  await expect(wards.getByRole("link", { name: /DataMeet Municipal_Spatial_Data/ })).toHaveAttribute("href", /9b4d1c2ece54cdeb6f5e8bad9ccad7844f783b17/);
  await expect(wards).toContainText("simplified and renamed from the 2016 DataMeet ward geometry");
  await expect(page.locator("#state-boundaries")).toContainText("Survey of India");
  await expect(page.locator("#gujarat-district-boundaries")).toContainText("Vav-Tharad");
  const type = page.locator("#typeface");
  await expect(type).toContainText("SIL Open Font License 1.1");
  await expect(type.getByRole("link", { name: "full licence text" })).toHaveAttribute("href", "/notices/hanken-grotesk-OFL.txt");
  expect((await page.request.get("/notices/hanken-grotesk-OFL.txt")).status()).toBe(200);
});

// The Noto fonts (OFL) and the sprites derived from tangrams/icons (MIT, Mapzen 2017) require their notices to travel with the assets.
test("Data credits carries the map font and symbol notices and serves the full text", async ({ page, request }) => {
  await page.goto("/data-credits");
  await expect(page.getByText("Copyright (c) 2017 Mapzen")).toBeVisible();
  await expect(page.getByText("The Noto Project Authors")).toBeVisible();
  const href = await page.getByRole("link", { name: "map font and symbol notices" }).getAttribute("href");
  expect(href).toBe("/notices/map-assets.txt");
  const res = await request.get(href!);
  expect(res.status()).toBe(200);
  const body = await res.text();
  expect(body).toContain("Copyright (c) 2017 Mapzen");
  expect(body).toContain("The above copyright notice and this permission notice shall be included in all");
  expect(body).toContain("028c18f713baecad011301ff7a69acc39bcc2ae7");
});

// SIL OFL: distributing the font files (the glyph PBFs we serve) needs the original copyright AND the full licence text with them.
test("the complete OFL text for the Noto fonts is served and linked from Data credits", async ({ page, request }) => {
  await page.goto("/data-credits");
  const href = await page.getByRole("link", { name: "SIL Open Font License text for the Noto fonts" }).getAttribute("href");
  expect(href).toBe("/notices/noto-OFL.txt");
  const body = await (await request.get(href!)).text();
  expect(body).toContain("Copyright 2022 The Noto Project Authors");
  expect(body).toContain("SIL OPEN FONT LICENSE Version 1.1");
  expect(body).toContain("PERMISSION & CONDITIONS");
});
