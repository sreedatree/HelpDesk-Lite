import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

type DemoAccount = "Maya" | "Leo" | "Jo" | "Ari";

function token(account: DemoAccount): string {
  const path = process.env.E2E_TOKENS_FILE;
  if (!path) throw new Error("Run this suite through infrastructure/e2e/run.sh.");
  const match = readFileSync(path, "utf8").match(new RegExp(`^${account} Swagger token: ([A-Za-z0-9_-]+)\\r?$`, "m"));
  if (!match) throw new Error(`Missing generated test token for ${account}.`);
  return match[1];
}

async function signIn(page: Page, account: DemoAccount) {
  await page.goto("/");
  await page.getByLabel("Local Swagger token").fill(token(account));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(page.getByRole("region", { name: "Ticket list" })).toBeVisible();
}

function ticket(page: Page, title: string) {
  return page.getByRole("region", { name: "Ticket list" }).getByRole("button", { name: title, exact: true });
}

test("requester search, filter clearing and account isolation", async ({ page }) => {
  await signIn(page, "Maya");
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  await expect(ticket(page, "Slow network")).toHaveCount(0);
  await expect(ticket(page, "Lab network adapter")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Manage accounts" })).toHaveCount(0);

  const search = page.getByRole("searchbox", { name: "Search tickets" });
  await search.pressSequentially("Printer");
  await expect(page).toHaveURL(/q=Printer/);
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  await expect(ticket(page, "Wi-Fi offline")).toHaveCount(0);
  await expect(page.locator(".ticket-count")).toHaveText("1 matching ticket");
  await search.press("ControlOrMeta+A");
  await search.press("Backspace");
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();
  await expect(page).not.toHaveURL(/q=/);
  await expect(page.locator(".ticket-count")).toHaveText("2 tickets");

  await page.getByRole("combobox", { name: "Team filter" }).selectOption({ label: "Team: Hardware" });
  await expect(page).toHaveURL(/team_id=40000000-0000-4000-8000-000000000002/);
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  await expect(ticket(page, "Wi-Fi offline")).toHaveCount(0);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();

  await page.getByRole("combobox", { name: "Team filter" }).selectOption({ label: "Team: Hardware" });
  await page.getByRole("button", { name: "Switch account" }).click();
  await expect(page.getByLabel("Local Swagger token")).toBeVisible();
  await expect(page).toHaveURL("http://127.0.0.1:13001/");
  await page.getByLabel("Local Swagger token").fill(token("Leo"));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(ticket(page, "Slow network")).toBeVisible();
  await expect(ticket(page, "Lab network adapter")).toBeVisible();
  await expect(ticket(page, "Wi-Fi offline")).toHaveCount(0);
  await expect(ticket(page, "Printer paper jam")).toHaveCount(0);
});

test("requester cannot see staff notes or directly access restricted resources", async ({ page, request }) => {
  await signIn(page, "Maya");
  await ticket(page, "Printer paper jam").click();
  await expect(page.getByRole("heading", { name: "Public replies" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Internal notes" })).toHaveCount(0);
  await expect(page.getByLabel("Write an internal note")).toHaveCount(0);

  const headers = { Authorization: `Bearer ${token("Maya")}` };
  expect((await request.get("/api/local/tickets")).status()).toBe(401);
  expect((await request.get("/api/local/admin/accounts", { headers })).status()).toBe(403);
  expect((await request.get("/api/local/tickets/50000000-0000-4000-8000-000000000003/internal-notes", { headers })).status()).toBe(403);
  expect((await request.get("/api/local/tickets/50000000-0000-4000-8000-000000000002", { headers })).status()).toBe(404);
});

test("agent sees team and assigned tickets with staff-only notes", async ({ page }) => {
  await signIn(page, "Jo");
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  await expect(ticket(page, "Lab network adapter")).toBeVisible();
  await expect(ticket(page, "Wi-Fi offline")).toHaveCount(0);
  await expect(ticket(page, "Slow network")).toHaveCount(0);
  await ticket(page, "Printer paper jam").click();
  const notes = page.getByRole("region", { name: "Internal notes" });
  await expect(notes.getByText("No notes yet.")).toBeVisible();
  await expect(notes.getByLabel("Write an internal note")).toBeEditable();
});

test("admin queue counts navigate to a filter and account directory", async ({ page }) => {
  await signIn(page, "Ari");
  await expect(page.getByRole("heading", { name: "Admin Queue" })).toBeVisible();
  for (const title of ["Wi-Fi offline", "Slow network", "Printer paper jam", "Lab network adapter"]) {
    await expect(ticket(page, title)).toBeVisible();
  }
  await expect(page.getByRole("button", { name: "View total tickets: 4" })).toBeEnabled();
  await page.getByRole("button", { name: "View awaiting triage: 4" }).click();
  await expect(page.getByRole("combobox", { name: "Priority filter" })).toHaveValue("awaiting_triage");
  await expect(page).toHaveURL(/priority=awaiting_triage/);
  await expect(page.locator(".ticket-count")).toHaveText("4 matching tickets");
  await page.getByRole("button", { name: "Manage accounts" }).click();
  await expect(page.getByRole("heading", { name: "Manage accounts" })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "Maya", exact: true })).toBeVisible();
});
