import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:13001";
const browser = process.env.E2E_BROWSER ?? "chromium";
if (browser !== "chromium" && browser !== "firefox" && browser !== "webkit") {
  throw new Error("E2E_BROWSER must be chromium, firefox or webkit.");
}

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["json", { outputFile: `playwright-report/${browser}-results.json` }]],
  use: {
    baseURL,
    browserName: browser,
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
