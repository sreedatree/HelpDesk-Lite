import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { resolve } from "node:path";
import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { signIn, ticket, token, type DemoAccount } from "./helpers";

export const ids = {
  Maya: "10000000-0000-4000-8000-000000000001",
  Leo: "10000000-0000-4000-8000-000000000002",
  Jo: "10000000-0000-4000-8000-000000000003",
  Ari: "10000000-0000-4000-8000-000000000004",
  Kim: "10000000-0000-4000-8000-000000000005",
  hardware: "d216d463-ffff-486f-ae39-9fd066021804",
  network: "d216d463-ffff-486f-ae39-9fd066021803",
  hardwareTeam: "40000000-0000-4000-8000-000000000002",
  networkTeam: "40000000-0000-4000-8000-000000000001",
};

export const headers = (account: DemoAccount) => ({ Authorization: `Bearer ${token(account)}` });
export const unique = (label: string) => `PW ${label} ${randomUUID().slice(0, 8)}`;

export async function api(request: APIRequestContext, account: DemoAccount, path: string, method = "GET", data?: object) {
  const response = await request.fetch(`/api/local/${path}`, { method, headers: headers(account), data });
  expect(response.ok(), `${method} ${path}: ${response.status()} ${await response.text()}`).toBeTruthy();
  return response.json();
}

export async function createTicket(request: APIRequestContext, title = unique("ticket"), account: DemoAccount = "Maya", category = ids.hardware) {
  return api(request, account, "tickets", "POST", {
    title, description: `Fictional browser test: ${title}`, category_id: category,
    impact: "blocked", request_id: randomUUID(),
  });
}

export async function act(request: APIRequestContext, account: DemoAccount, id: string, action: string, fields = {}) {
  const current = await api(request, account, `tickets/${id}`);
  return api(request, account, `tickets/${id}${action === "priority" ? "" : `/${action}`}`,
    action === "priority" ? "PATCH" : "POST", { version: current.version, ...fields });
}

export async function closeTicket(request: APIRequestContext, id: string) {
  await act(request, "Jo", id, "claim");
  await act(request, "Jo", id, "start");
  return act(request, "Jo", id, "resolve", { resolution: "Fictional issue fixed and verified." });
}

export async function openTicket(page: Page, account: DemoAccount, title: string) {
  await signIn(page, account);
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(title);
  await ticket(page, title).click();
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: title, exact: true }).getByText("Ticket ID", { exact: true })).toBeVisible();
}

export async function fillTicketForm(page: Page, title: string) {
  const form = page.getByRole("form", { name: /New Ticket|New linked follow-up/ });
  await form.getByLabel("Title", { exact: true }).fill(title);
  await form.getByLabel("Description", { exact: true }).fill(`Fictional report: ${title}`);
  await expect(form.getByRole("combobox", { name: "Category", exact: true })).toBeEnabled();
  await form.getByRole("combobox", { name: "Category", exact: true }).selectOption(ids.hardware);
  await form.getByRole("combobox", { name: "Impact", exact: true }).selectOption("blocked");
  return form;
}

// Only the dedicated disposable Compose project is reachable here. SQL is used
// for time-dependent fixtures; all interactions under test go through the UI/API.
export function fixtureSql(sql: string) {
  if (!process.env.E2E_TOKENS_FILE) throw new Error("Use infrastructure/e2e/run.sh with the disposable database.");
  return execFileSync("docker", ["compose", "-p", "helpdesk-lite-e2e", "-f", "compose.e2e.yaml",
    "exec", "-T", "postgres", "psql", "-X", "-U", "postgres", "-d", "helpdesk_lite", "-v", "ON_ERROR_STOP=1", "-At"],
  { cwd: resolve(process.cwd(), ".."), input: sql, encoding: "utf8" });
}

export function ageTicket(id: string, kind: "expired" | "overdue" | "reminder") {
  if (!/^[0-9a-f-]{36}$/.test(id)) throw new Error("Invalid fixture UUID");
  if (kind === "expired") {
    fixtureSql(`UPDATE tickets SET created_at = now() - interval '10 days',
      cycle_started_at = now() - interval '10 days', closed_at = now() - interval '8 days',
      updated_at = now() - interval '8 days' WHERE id = '${id}';
      UPDATE resolutions SET cycle_started_at = now() - interval '10 days',
      closed_at = now() - interval '8 days' WHERE ticket_id = '${id}';`);
  } else {
    fixtureSql(`UPDATE tickets SET created_at = now() - interval '5 hours',
      cycle_started_at = now() - interval '5 hours', sla_started_at = now() - interval '4 hours',
      due_at = now() ${kind === "overdue" ? "- interval '1 hour'" : "+ interval '30 minutes'"}
      WHERE id = '${id}';`);
  }
}
