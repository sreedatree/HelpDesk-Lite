import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:13001";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: "list",
  use: {
    baseURL,
    browserName: "chromium",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
  webServer: {
    command: "node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port 13001",
    url: baseURL,
    reuseExistingServer: false,
    timeout: 120_000,
    env: { HELPDESK_AUTH_MODE: "disabled", HELPDESK_KENDO: "0", NEXT_TELEMETRY_DISABLED: "1" },
    stdout: "ignore",
    stderr: "pipe",
  },
});
