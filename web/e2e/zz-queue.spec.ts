import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import { signIn, ticket, token } from "./helpers";
import { act, api, closeTicket, createTicket, headers, ids, unique } from "./feature-helpers";
import { sortLabels } from "../app/ticket-query";

test("every queue filter, date validation and clearing returns matching records", async ({ page, request }) => {
  const prefix = unique("filters");
  const hardware = await createTicket(request, `${prefix} hardware`);
  const network = await createTicket(request, `${prefix} network`, "Leo", ids.network);
  await act(request, "Ari", hardware.id, "priority", { priority: "high" });
  await act(request, "Jo", hardware.id, "claim");
  await act(request, "Jo", hardware.id, "start");
  await signIn(page, "Ari");
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(prefix);
  await expect(page.locator(".ticket-count")).toHaveText("2 matching tickets");
  const filters: [string, string, string][] = [
    ["Status filter", "in_progress", hardware.title],
    ["Priority filter", "high", hardware.title],
    ["Priority filter", "awaiting_triage", network.title],
    ["Team filter", ids.hardwareTeam, hardware.title],
    ["Category filter", ids.network, network.title],
    ["Requester filter", ids.Maya, hardware.title],
    ["Assignee filter", ids.Jo, hardware.title],
    ["Assignee filter", "unassigned", network.title],
  ];
  for (const [label, value, title] of filters) {
    await page.getByRole("combobox", { name: label, exact: true }).selectOption(value);
    await expect(page.locator(".ticket-count")).toHaveText("1 matching ticket");
    await expect(ticket(page, title)).toBeVisible();
    await page.getByRole("button", { name: "Clear filters", exact: true }).click();
    await expect(page.locator(".ticket-count")).toHaveText("2 matching tickets");
  }
  await page.getByRole("button", { name: "Date range", exact: true }).click();
  await page.getByLabel("From", { exact: true }).fill("2026-12-26");
  await page.getByLabel("Through", { exact: true }).fill("2026-12-24");
  await expect(page.getByRole("button", { name: "Apply dates", exact: true })).toBeDisabled();
  await expect(page.getByRole("form", { name: "Updated date range" }).getByRole("alert")).toContainText("Start date must be on or before the end date.");
  const today = hardware.updated_at.slice(0, 10);
  await page.getByLabel("From", { exact: true }).fill(today);
  await page.getByLabel("Through", { exact: true }).fill(today);
  await page.getByRole("button", { name: "Apply dates", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`updated_from=${today}`));
  await expect(page.locator(".ticket-count")).toHaveText("2 matching tickets");
  await page.getByRole("button", { name: "Clear filters", exact: true }).click();
  await expect(page).not.toHaveURL(/updated_from=/);
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(hardware.id);
  await expect(page.locator(".ticket-count")).toHaveText("1 matching ticket");
  await expect(ticket(page, hardware.title)).toBeVisible();
});

test("every sort choice matches the API's complete ordering", async ({ page, request }) => {
  const prefix = unique("sort");
  const a = await createTicket(request, `${prefix} A`);
  const b = await createTicket(request, `${prefix} B`);
  const c = await createTicket(request, `${prefix} C`);
  await act(request, "Jo", a.id, "priority", { priority: "high" });
  await act(request, "Jo", b.id, "priority", { priority: "low" });
  await closeTicket(request, c.id);
  await act(request, "Jo", b.id, "claim");
  await act(request, "Jo", b.id, "start");
  await signIn(page, "Maya");
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(prefix);
  const results = page.getByRole("region", { name: "Ticket list", exact: true });
  for (const sort of Object.keys(sortLabels)) {
    await page.getByLabel("Sort by", { exact: true }).selectOption(sort);
    const expected = (await api(request, "Maya", `tickets?q=${encodeURIComponent(prefix)}&sort=${sort}`)).items.map((t: { title: string }) => t.title);
    await expect(results.locator("tbody th button")).toHaveText(expected);
  }
});

test("saved links, refresh and invalid parameters restore safe queue state after independent sign-in", async ({ page, request }) => {
  const created = await createTicket(request, unique("saved URL"));
  await signIn(page, "Maya");
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(created.title);
  await page.getByRole("combobox", { name: "Status filter", exact: true }).selectOption("open");
  await page.getByLabel("Sort by", { exact: true }).selectOption("title_desc");
  await expect(page).toHaveURL(/sort=title_desc/);
  const savedURL = page.url();
  await page.reload();
  await expect(page.getByLabel("Local Swagger token")).toBeVisible();
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets", exact: true }).click();
  await expect(ticket(page, created.title)).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Status filter", exact: true })).toHaveValue("open");
  await expect(page.getByLabel("Sort by", { exact: true })).toHaveValue("title_desc");
  expect(page.url()).toBe(savedURL);
  await page.goto("/?status=bad&priority=bad&team_id=bad&sort=bad&page=-2&updated_from=2026-02-31");
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Status filter", exact: true })).toHaveValue("");
  await expect(page.getByLabel("Sort by", { exact: true })).toHaveValue("updated_desc");
  await expect(page.getByRole("region", { name: "Ticket list", exact: true }).getByRole("button", { name: "Previous", exact: true })).toBeDisabled();
});

test("queue outage and missing ticket offer working recovery", async ({ page }) => {
  await signIn(page, "Maya");
  let queueUnavailable = true;
  await page.route("**/api/local/tickets?*", route => queueUnavailable
    ? route.fulfill({ status: 503, json: { detail: "Fictional service interruption" } }) : route.continue());
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByRole("region", { name: "Ticket list", exact: true }).getByRole("alert")).toContainText("Couldn’t load tickets.");
  queueUnavailable = false;
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  let missing = true;
  await page.route("**/api/local/tickets/50000000-0000-4000-8000-000000000003", route => missing
    ? route.fulfill({ status: 404, json: { detail: "Ticket unavailable" } }) : route.continue());
  await ticket(page, "Printer paper jam").click();
  await expect(page.getByRole("region", { name: "Ticket details", exact: true }).getByRole("alert")).toContainText("This ticket is unavailable.");
  missing = false;
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByText("The lab printer is jammed.", { exact: true })).toBeVisible();
});

test("pagination, stale page correction and multi-page Excel export preserve order and exclude staff notes", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000);
  const prefix = unique("pages");
  for (let i = 0; i < 28; i++) await createTicket(request, `${prefix} ${String(i).padStart(2, "0")}`);
  const note = unique("secret never exported");
  const first = (await api(request, "Maya", `tickets?q=${encodeURIComponent(prefix)}&sort=title_asc`)).items[0];
  await api(request, "Jo", `tickets/${first.id}/internal-notes`, "POST", { body: note, request_id: randomUUID() });
  await signIn(page, "Maya");
  await page.getByRole("searchbox", { name: "Search tickets" }).fill(prefix);
  await page.getByLabel("Sort by", { exact: true }).selectOption("title_asc");
  const list = page.getByRole("region", { name: "Ticket list", exact: true });
  await expect(list.locator("tbody tr")).toHaveCount(25);
  await list.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(list.locator("tbody th button")).toHaveText([25, 26, 27].map(i => `${prefix} ${i}`));
  await expect(list.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
  const downloading = page.waitForEvent("download");
  await list.getByRole("button", { name: "Export to Excel", exact: true }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/\.xlsx$/);
  const path = testInfo.outputPath("fictional-export.xlsx");
  await download.saveAs(path);
  const exported = JSON.parse(execFileSync("../api/.venv/bin/python", ["-c", `
import json, sys, zipfile, xml.etree.ElementTree as E
ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
with zipfile.ZipFile(sys.argv[1]) as z:
    strings = [''.join(si.itertext()) for si in E.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si', ns)] if 'xl/sharedStrings.xml' in z.namelist() else []
    rows = []
    for row in E.fromstring(z.read('xl/worksheets/sheet1.xml')).findall('.//s:sheetData/s:row', ns):
        values = []
        for c in row.findall('s:c', ns):
            v = c.find('s:v', ns)
            values.append(strings[int(v.text)] if c.get('t') == 's' else ''.join(c.find('s:is', ns).itertext()) if c.get('t') == 'inlineStr' else v.text if v is not None else '')
        rows.append(values)
    print(json.dumps({'rows': rows, 'strings': strings}))
`, path], { encoding: "utf8" }));
  const titles = exported.rows.flat().filter((v: string) => typeof v === "string" && v.startsWith(prefix));
  expect(titles).toEqual(Array.from({ length: 28 }, (_, i) => `${prefix} ${String(i).padStart(2, "0")}`));
  expect(exported.rows.flat().join("\n")).not.toContain(note);
  expect(exported.rows).toHaveLength(29);
  await list.getByRole("button", { name: "Previous", exact: true }).click();
  await expect(list.locator("tbody tr")).toHaveCount(25);
  await page.goto(`/?q=${encodeURIComponent(prefix)}&sort=title_asc&page=9999`);
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets", exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(list.locator("tbody tr")).toHaveCount(3);
});

test("direct protected routes reject unsigned, requester and agent administration attempts", async ({ request }) => {
  const protectedPaths = ["admin/accounts", "admin/teams", "admin/categories", "tickets/archived", "tickets/operational-counts", "tickets/assignment-agents", "deadline-escalations"];
  for (const path of protectedPaths) {
    expect((await request.get(`/api/local/${path}`)).status(), path).toBe(401);
    for (const account of ["Maya", "Jo"] as const)
      expect((await request.get(`/api/local/${path}`, { headers: headers(account) })).status(), `${account} ${path}`).toBe(403);
  }
  expect((await request.post("/api/local/deadline-reminders/check", { headers: headers("Maya") })).status()).toBe(403);
  const other = "50000000-0000-4000-8000-000000000002";
  for (const path of [`tickets/${other}`, `tickets/${other}/comments`, `tickets/${other}/attachments`])
    expect((await request.get(`/api/local/${path}`, { headers: headers("Maya") })).status(), path).toBe(404);
});
