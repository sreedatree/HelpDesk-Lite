import { readFileSync } from "node:fs";
import { expect, type Page } from "@playwright/test";

export type DemoAccount = "Maya" | "Leo" | "Jo" | "Ari" | "Kim";

export function token(account: DemoAccount): string {
  const path = process.env.E2E_TOKENS_FILE;
  if (!path) throw new Error("Run this suite through infrastructure/e2e/run.sh.");
  const match = readFileSync(path, "utf8").match(new RegExp(`^${account} Swagger token: ([A-Za-z0-9_-]+)\\r?$`, "m"));
  if (!match) throw new Error(`Missing generated test token for ${account}.`);
  return match[1];
}

export async function signIn(page: Page, account: DemoAccount) {
  await page.goto("/");
  await page.getByLabel("Local Swagger token").fill(token(account));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(page.getByRole("region", { name: "Ticket list" }).locator(".ticket-count")).toBeVisible();
}

export function ticket(page: Page, title: string) {
  return page.getByRole("region", { name: "Ticket list" }).getByRole("button", { name: title, exact: true });
}
