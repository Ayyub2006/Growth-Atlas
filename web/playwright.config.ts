import { defineConfig } from "@playwright/test";

// Runs against the live stack (Caddy on loopback). BASE_URL overrides for other targets.
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 45_000,
  retries: 0,
  workers: 1, // one at a time: the INP and CLS budget tests need the CPU to themselves (two workers made INP read 350 to 416 ms)
  reporter: [["list"]],
  use: { baseURL: process.env.BASE_URL ?? "http://127.0.0.1:8088" },
});
