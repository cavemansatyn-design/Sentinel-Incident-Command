import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 30_000,
  use: {
    baseURL: "http://127.0.0.1:8100",
    viewport: { width: 1440, height: 1080 },
    launchOptions: { executablePath: process.env.CHROMIUM_PATH || undefined },
  },
  webServer: process.env.SENTINEL_EXTERNAL_SERVER
    ? undefined
    : {
        command: `cd ../.. && "${process.env.SENTINEL_PYTHON || "python"}" scripts/serve.py`,
        url: "http://127.0.0.1:8100/ready",
        reuseExistingServer: false,
        timeout: 20_000,
      },
});
