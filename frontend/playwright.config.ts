import { defineConfig, devices } from "@playwright/test";

// Runs against a live stack (`make up-ui`) with a local model; runs take tens of seconds.
export default defineConfig({
  testDir: "e2e",
  timeout: 240_000,
  expect: { timeout: 180_000 },
  workers: 1,
  use: { baseURL: process.env.UI_URL ?? "http://localhost:8080", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
