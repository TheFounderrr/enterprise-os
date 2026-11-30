import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  timeout: 60000,
  use: {
    channel: process.env.E2E_CHANNEL, baseURL: process.env.E2E_URL || "http://localhost:3000",
    trace: process.env.CI ? "off" : "retain-on-failure", screenshot: "off", video: "off",
  },
  projects: [
    { name:"desktop", use:{ ...devices["Desktop Chrome"] } },
    { name:"mobile", use:{ ...devices["iPhone 13"], defaultBrowserType:"chromium" } },
  ],
});
