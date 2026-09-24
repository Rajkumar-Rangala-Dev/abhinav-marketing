import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests for the storefront and admin console.
 *
 * These drive a real browser against a running app, so they need the API, the
 * web server and Postgres up. They also **write real data**: accounts and orders
 * are created and left behind. Point them at a disposable database, never at
 * production. `python -m app.reset --yes` clears up afterwards.
 *
 *   cd api && python -m uvicorn app.main:app --port 8000
 *   cd web && npm run build && npm run start
 *   cd web && npm run e2e
 */
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  // A shop journey is inherently sequential; parallel workers would race for
  // the same stock and make failures hard to read.
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  timeout: 90_000,
  expect: { timeout: 15_000 },

  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    // Mid-range Android is the realistic case for this shop, but the admin
    // console is desktop work, so tests run at a desktop size by default.
    viewport: { width: 1280, height: 800 },
  },

  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
});
