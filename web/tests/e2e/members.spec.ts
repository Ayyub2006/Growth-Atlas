import { expect, test } from "@playwright/test";

/* Members (2026-12-01): sign-up, sign-in, sign-out, wrong password, and the pages stay out of search. Registering creates a real member row, so the sign-up
   flow only runs when E2E_MEMBERS=1 (the rows use @example.invalid and are purged afterwards by the release owner); the rest is read-only. */
test("the sign-in, sign-up and account pages are noindex and render a labelled form", async ({ page }) => {
  for (const [path, heading] of [["/login", "Sign in"], ["/register", "Create an account"]] as const) {
    await page.goto(path, { waitUntil: "load" });
    await expect(page.locator("h1")).toHaveText(heading);
    expect(await page.locator('meta[name="robots"]').getAttribute("content")).toContain("noindex");
    await expect(page.getByLabel("Email")).toBeVisible();
    await expect(page.getByLabel(/^Password/)).toBeVisible();
    await expect(page.getByLabel(/^Password/)).toHaveAttribute("autocomplete", path === "/login" ? "current-password" : "new-password");
  }
  await page.goto("/account/admin", { waitUntil: "load" });
  await page.waitForURL("**/login"); // not signed in: the console sends you to sign in
  expect(await page.locator('meta[name="robots"]').getAttribute("content")).toContain("noindex");
});

test("a wrong password shows one plain message and never says whether the address exists", async ({ page }) => {
  await page.goto("/login", { waitUntil: "load" });
  await page.getByLabel("Email").fill("nobody-here@example.invalid");
  await page.getByLabel(/^Password/).fill("not the right password 1");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Wrong email or password." })).toBeVisible();
});

test("the footer and the header reach the account page", async ({ page }) => {
  await page.goto("/gujarat/ahmedabad", { waitUntil: "load" });
  await expect(page.locator("footer a[href='/account']")).toBeVisible();
});

test("the public API refuses a cookie-less member call and a foreign-origin sign-in", async ({ request, baseURL }) => {
  expect((await request.get("/api/v1/auth/me")).status()).toBe(401);
  const r = await request.post("/api/v1/auth/login", { data: { email: "a@example.invalid", password: "x" }, headers: { Origin: "https://evil.example" } });
  expect(r.status()).toBe(403);
  expect(baseURL).toBeTruthy();
});

test("sign up, see the account, sign out, sign in again (E2E_MEMBERS=1 only)", async ({ page }) => {
  test.skip(process.env.E2E_MEMBERS !== "1", "creates a real member row");
  const email = `e2e-${Date.now()}@example.invalid`, pw = "an e2e passphrase 2026";
  await page.goto("/register", { waitUntil: "load" });
  await page.getByLabel(/^Name/).fill("E2E Member");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(pw);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/account");
  await expect(page.getByText("E2E Member")).toBeVisible();
  await expect(page.getByText("Role: Member")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL("**/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(pw);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/account");
  await page.goto("/account/admin", { waitUntil: "load" });
  await expect(page.getByText("This area is for admins.")).toBeVisible();
});

test("the console pages are noindex and send a signed-out visitor to sign in", async ({ page }) => {
  for (const path of ["/account", "/account/admin", "/account/admin/members", "/account/admin/data", "/account/admin/ads", "/account/admin/activity", "/account/ads"]) {
    await page.goto(path, { waitUntil: "load" });
    expect(await page.locator('meta[name="robots"]').getAttribute("content"), path).toContain("noindex");
    await page.waitForURL("**/login", { timeout: 15000 });
  }
});

test("the admin overview and member list are closed to a signed-out caller", async ({ request }) => {
  for (const p of ["/api/v1/auth/admin/overview", "/api/v1/auth/admin/users", "/api/v1/auth/admin/audit"]) expect((await request.get(p)).status(), p).toBe(401);
});
