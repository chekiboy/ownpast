import { defineConfig, devices } from "@playwright/test";

const withoutAnAgentsToken = { OWNPAST_TOKEN: "", WHAAT_TOKEN: "" };

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  use: { baseURL: "http://localhost:5173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: { command: "pnpm dev", url: "http://localhost:5173", env: withoutAnAgentsToken },
});
