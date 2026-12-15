import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  testMatch: "library.spec.ts",
  outputDir: "../test-results/library",
  workers: 1,
  use: { channel: process.env.E2E_CHANNEL, reducedMotion: "reduce" },
});
