import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  use: { baseURL: "http://localhost:5173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // the dev server reads the test instance's token file only when no token comes from the agent's environment
  webServer: {
    command: "pnpm dev",
    url: "http://localhost:5173",
    reuseExistingServer: false,
    env: { OWNPAST_TOKEN: "", WHAAT_TOKEN: "" },
  },
});
