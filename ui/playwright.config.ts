import { defineConfig, devices } from "@playwright/test";

// the dev server prefers a token from the env to the instance's token file, and an agent's token sees only its
// own reports
const withoutAnAgentsToken = { OWNPAST_TOKEN: "", WHAAT_TOKEN: "" };

export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  use: { baseURL: "http://localhost:5173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // a dev server already running on 5173 may proxy to the live instance
  webServer: {
    command: "pnpm dev",
    url: "http://localhost:5173",
    reuseExistingServer: false,
    env: withoutAnAgentsToken,
  },
});
