import { expect, test } from "@playwright/test";

const BOPAL = "/gujarat/ahmedabad/bopal";
const html = async (request: import("@playwright/test").APIRequestContext, path: string) => {
  const res = await request.get(path);
  return { status: res.status(), body: await res.text() };
};
const robotsOf = (body: string) => body.match(/<meta name="robots" content="([^"]*)"/)?.[1] ?? "";

test("Bopal server HTML shows a price only as a range (or Tracking when none), never a single figure", async ({ request }) => {
  const { status, body } = await html(request, BOPAL);
  expect(status).toBe(200);
  // The only ₹ amounts allowed outside the projects table are the two ends of a range; the projects table holds promoter-declared unit-price bounds.
  const outside = body.split('id="projects"')[0]; // the projects section is last in the DOM
  const ranged = /₹\s?[\d,]+\s?[–-]\s?₹\s?[\d,]+/.test(outside);
  expect(ranged || body.includes("Tracking this area"), "a range, or Tracking when there is no price").toBe(true);
  expect(outside.replace(/₹\s?[\d,]+\s?[–-]\s?₹\s?[\d,]+/g, ""), "no single price figure").not.toMatch(/₹\s?\d/);
});

test("an unknown locality is a real 404, never a fabricated page", async ({ request }) => {
  expect((await request.get("/gujarat/ahmedabad/nowhere")).status()).toBe(404);
  expect((await request.get("/maharashtra/ahmedabad/bopal")).status()).toBe(404);
  expect((await request.get("/gujarat/atlantis")).status()).toBe(404);
});

test("the provisional RBI quarter keeps its short tick and caption in the HTML", async ({ request }) => {
  const { body } = await html(request, BOPAL);
  expect(body).toContain("Q1 ’27*");
  expect(body).toContain("Provisional: Q1 FY2026–27");
});

test("no literal template marker leaks into any page", async ({ request }) => {
  for (const p of ["/", "/gujarat", "/gujarat/ahmedabad", BOPAL, "/data-credits", "/how-we-calculate"]) {
    const { status, body } = await html(request, p);
    expect(status, p).toBe(200);
    expect(body, p).not.toContain("${");
    expect(body.replace(/<script[\s\S]*?<\/script>/g, ""), p).not.toMatch(/\bundefined\b|\bNaN\b|\[object Object\]/);
  }
});

test("a locality page's robots and the locality sitemap always agree", async ({ request }) => {
  // whatever the live data says (city gate, typed ranges): a page is listed in the sitemap exactly when it is indexable
  const sitemap = (await html(request, "/sitemaps/locality")).body;
  for (const slug of ["bopal", "asarwa", "dholka", "gota"]) {
    const { body } = await html(request, `/gujarat/ahmedabad/${slug}`);
    const robots = robotsOf(body);
    expect(["index, follow", "noindex, follow"], slug).toContain(robots);
    expect(sitemap.includes(`/gujarat/ahmedabad/${slug}<`), `${slug} (${robots})`).toBe(robots === "index, follow");
  }
});

test("the India page is indexable with valid JSON-LD", async ({ request }) => {
  const { body } = await html(request, "/");
  expect(robotsOf(body)).toBe("index, follow");
  const blocks = [...body.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map((m) => JSON.parse(m[1]));
  const types = blocks.map((b) => b["@type"]);
  expect(types).toEqual(expect.arrayContaining(["Country", "BreadcrumbList", "Dataset"]));
  for (const b of blocks) {
    expect(b["@context"]).toBe("https://schema.org");
    expect(JSON.stringify(b)).not.toContain("FAQPage");
  }
  const crumb = blocks.find((b) => b["@type"] === "BreadcrumbList");
  expect(crumb.itemListElement[0]).toMatchObject({ position: 1, name: "India" });
  expect(crumb.itemListElement[0].item).toMatch(/^https?:\/\//);
});

test("the sitemap lists no noindex page and robots.txt keeps admin and API out", async ({ request }) => {
  const idx = await html(request, "/sitemap.xml");
  expect(idx.body).toContain("/sitemaps/locality");
  const loc = await html(request, "/sitemaps/locality");
  expect(loc.status).toBe(200); // which localities it lists is checked against each page's robots above
  const country = await html(request, "/sitemaps/country");
  expect(country.body).toContain("<loc>");
  const robots = (await html(request, "/robots.txt")).body;
  expect(robots).toContain("Disallow: /admin");
  expect(robots).not.toMatch(/Disallow: \/\s/); // pages decide their own indexing
  expect((await request.get("/llms.txt")).status()).toBe(404);
});

test("a district absent from the export says no records in this export", async ({ request }) => {
  const { body } = await html(request, "/gujarat");
  expect(body.toLowerCase()).toContain("no records in this export (coverage unknown)");
});

test("the Budget lens never shows a size for a tracking area", async ({ page }) => {
  // mocked, so it holds whatever the live data says: every area is Tracking for every type
  await page.route("**/api/v1/budget-lens*", async (rt) => {
    const u = new URL(rt.request().url());
    const slugs = (u.searchParams.get("areas") ?? "").split(",");
    await rt.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ budget_inr: 1, type: "flat", areas: slugs.map((s) => ({ slug: s, name: s, status: "tracking", message: "Tracking this area" })), assumptions: [] }) });
  });
  await page.route("**/api/v1/cities/*/localities*", (rt) => rt.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ localities: [] }) }));
  await page.goto(BOPAL);
  const lens = page.locator("#budget");
  await lens.scrollIntoViewIfNeeded(); // the lens code loads as the section nears the viewport
  await expect(lens.getByText("Prices for these areas are still being tracked")).toBeVisible({ timeout: 15_000 });
  await expect(lens).not.toContainText(/about [\d,]+ to/);
});

test("the ad card opens with Enter and closes with Esc", async ({ page }) => {
  await page.goto(BOPAL);
  const slot = page.locator('[data-slot="feature"] button.house');
  await expect(slot).toContainText("Advertise here");
  await slot.focus();
  await page.keyboard.press("Enter");
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  await expect(dlg).toContainText("Advertise here");
  await page.keyboard.press("Escape");
  await expect(dlg).toBeHidden();
  await expect(slot).toBeFocused();
  await expect(page.locator("[data-slot]")).toHaveCount(5);
});

test("the state map draws its district layer", async ({ page }) => {
  await page.goto("/gujarat");
  await page.waitForLoadState("networkidle");
  await page.mouse.move(20, 20); // the map code loads on first interaction (after hydration)
  await page.mouse.move(80, 90);
  await expect(page.locator('#side')).toBeVisible();
  await expect(page.locator('.map[data-ready="1"]')).toHaveCount(1, { timeout: 20_000 });
  await expect(page.locator(".map canvas")).toBeVisible();
});

test("no schema key shows in visitor copy outside How we calculate", async ({ request }) => {
  const pages = ["/", "/gujarat", "/gujarat/ahmedabad", BOPAL, "/data-credits", "/projects/37290"];
  for (const p of pages) {
    const { body } = await html(request, p);
    const text = body.replace(/<script[\s\S]*?<\/script>/g, "").replace(/<[^>]+>/g, " ");
    for (const key of ["_date", "ptype", "area_basis", "families_used", "completion_date", "start_date"]) expect(text, `${p} shows ${key}`).not.toContain(key);
  }
});

test("on a phone Bopal shows 6 project cards, then a keyboard reveal for the rest", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 360, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(BOPAL, { waitUntil: "networkidle" });
  await expect(page.locator("#pcards > li")).toHaveCount(6);
  const btn = page.locator('button[aria-controls="pcards"]');
  await expect(btn).toHaveText(/See all \d+ recent projects/);
  await expect(btn).toHaveAttribute("aria-expanded", "false");
  await btn.focus();
  await page.keyboard.press("Enter");
  await expect(btn).toHaveAttribute("aria-expanded", "true");
  expect(await page.locator("#pcards > li").count()).toBeGreaterThan(6);
  await ctx.close();
});
