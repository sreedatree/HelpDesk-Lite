import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { signIn, ticket, token } from "./helpers";
import { act, ageTicket, api, closeTicket, createTicket, fillTicketForm, fixtureSql, headers, ids, openTicket, unique } from "./feature-helpers";

test("invalid sign-in fails closed and a valid token recovers", async ({ page, request }) => {
  await page.goto("/");
  await page.getByLabel("Local Swagger token").fill("invalid-fictional-token");
  await page.getByRole("button", { name: "View tickets" }).click();
  // The demo shell remains visible on denial; protected content and actions must not.
  const queue = page.getByRole("region", { name: "Ticket list", exact: true });
  await expect(queue.getByRole("alert")).toContainText("This token is invalid or expired.");
  await expect(queue.getByRole("region", { name: "Ticket results table" })).toHaveCount(0);
  await expect(queue.getByRole("button", { name: "Export to Excel" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "New Ticket", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Manage accounts", exact: true })).toHaveCount(0);
  const invalidHeaders = { Authorization: "Bearer invalid-fictional-token" };
  for (const path of ["tickets", "me"]) {
    expect((await request.get(`/api/local/${path}`, { headers: invalidHeaders })).status()).toBe(401);
  }
  await page.getByRole("button", { name: "Switch account", exact: true }).click();
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets", exact: true }).click();
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();
  expect(new URL(page.url()).search).not.toContain(token("Maya"));
});

test("requester validates, submits and reads a new ticket; another requester cannot read it", async ({ page, request }) => {
  const title = unique("create");
  await signIn(page, "Maya");
  await page.getByRole("button", { name: "New Ticket", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Category", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Submit ticket", exact: true }).click();
  expect(await page.getByLabel("Title", { exact: true }).evaluate(el => (el as HTMLInputElement).validity.valid)).toBe(false);
  const form = await fillTicketForm(page, title);
  await form.getByLabel("Title", { exact: true }).fill("   ");
  await form.getByRole("button", { name: "Submit ticket", exact: true }).click();
  await expect(form.getByRole("alert")).toHaveText("Enter a title and description.");
  await form.getByLabel("Title", { exact: true }).fill(title);
  const saved = page.waitForResponse(r => r.url().endsWith("/api/local/tickets") && r.request().method() === "POST");
  await form.getByRole("button", { name: "Submit ticket", exact: true }).click();
  const response = await saved;
  expect(response.status()).toBe(201);
  const created = await response.json();
  await expect(page.getByRole("status").filter({ hasText: "Ticket submitted." })).toContainText(title);
  await ticket(page, title).click();
  await expect(page.getByText(`Fictional report: ${title}`, { exact: true })).toBeVisible();
  expect((await request.get(`/api/local/tickets/${created.id}`, { headers: headers("Leo") })).status()).toBe(404);
  expect(created.requester_id).toBe(ids.Maya);
});

test("lost creation response retries the same request without duplicating the ticket", async ({ page, request }) => {
  const title = unique("retry create");
  const submitted: string[] = [];
  await signIn(page, "Maya");
  await page.getByRole("button", { name: "New Ticket", exact: true }).click();
  const form = await fillTicketForm(page, title);
  await page.route("**/api/local/tickets", async route => {
    if (route.request().method() !== "POST") return route.continue();
    submitted.push(route.request().postDataJSON().request_id);
    const response = await route.fetch();
    if (submitted.length === 1) await route.abort("failed");
    else await route.fulfill({ response });
  });
  await form.getByRole("button", { name: "Submit ticket", exact: true }).click();
  await expect(form.getByRole("alert")).toContainText("Your draft is still here");
  await expect(form.getByLabel("Title", { exact: true })).toHaveValue(title);
  await form.getByRole("button", { name: "Submit ticket", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Ticket submitted." })).toBeVisible();
  expect(submitted).toHaveLength(2);
  expect(submitted[0]).toBe(submitted[1]);
  expect((await api(request, "Maya", `tickets?q=${encodeURIComponent(title)}`)).total).toBe(1);
});

test("category load failure offers a working retry and preserves the ticket draft", async ({ page }) => {
  await signIn(page, "Maya");
  let unavailable = true;
  await page.route("**/api/local/categories", route => unavailable
    ? route.fulfill({ status: 503, json: { detail: "Test outage" } }) : route.continue());
  await page.getByRole("button", { name: "New Ticket", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Draft survives category retry");
  const form = page.getByRole("form", { name: "New Ticket", exact: true });
  await expect(form.getByRole("alert")).toContainText("Couldn’t load categories.");
  await expect(form.getByRole("button", { name: "Submit ticket", exact: true })).toBeDisabled();
  unavailable = false;
  await form.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(form.getByRole("combobox", { name: "Category", exact: true })).toBeEnabled();
  await expect(form.getByLabel("Title", { exact: true })).toHaveValue("Draft survives category retry");
  await expect(form.getByRole("alert")).toHaveCount(0);
});

test("agent triages, claims, starts and resolves; requester reads history and reopens", async ({ page, request }) => {
  const created = await createTicket(request, unique("lifecycle"));
  await openTicket(page, "Jo", created.title);
  await page.getByLabel("Set priority").selectOption("high");
  await page.getByRole("button", { name: "Save priority" }).click();
  await expect(page.getByText("Priority updated.", { exact: true })).toBeVisible();
  await expect(page.getByText("Resolution target", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Claim ticket", exact: true }).click();
  await expect(page.getByText("Assigned to you", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Start work", exact: true }).click();
  await expect(page.getByText("Ticket moved to In progress.", { exact: true })).toBeVisible();
  await page.getByLabel("Public resolution", { exact: true }).fill("Replaced fictional cable and verified connectivity.");
  await page.getByRole("button", { name: "Resolve and close", exact: true }).click();
  await expect(page.getByText("Ticket resolved and closed.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Write a public reply")).toHaveCount(0);
  await expect(page.getByLabel("Upload evidence")).toHaveCount(0);
  await openTicket(page, "Maya", created.title);
  await expect(page.getByRole("region", { name: "Resolution history" })).toContainText("Replaced fictional cable");
  await page.getByRole("button", { name: "Reopen ticket", exact: true }).click();
  await expect(page.getByText("Ticket reopened.", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Resolution history" })).toContainText("Reopened by Maya");
  await expect(page.getByLabel("Write a public reply")).toBeEditable();
  const reopened = await api(request, "Maya", `tickets/${created.id}`);
  expect(reopened.status).toBe("open");
  expect(reopened.resolution_history).toHaveLength(1);
});

test("expired reopening creates a linked follow-up and preserves the closed original", async ({ page, request }) => {
  const original = await createTicket(request, unique("expired"));
  await closeTicket(request, original.id);
  ageTicket(original.id, "expired");
  await openTicket(page, "Maya", original.title);
  await expect(page.getByText("The seven-day reopening window has ended.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Reopen ticket", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Create linked follow-up" }).click();
  const title = unique("follow-up");
  const form = await fillTicketForm(page, title);
  await form.getByRole("button", { name: "Submit follow-up" }).click();
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  await page.getByRole("button", { name: "View original ticket" }).click();
  await expect(page.getByRole("heading", { name: original.title, exact: true })).toBeVisible();
  expect((await api(request, "Maya", `tickets/${original.id}`)).status).toBe("closed");
  const followups = await api(request, "Maya", `tickets?q=${encodeURIComponent(title)}`);
  expect(followups.total).toBe(1);
  expect((await api(request, "Maya", `tickets/${followups.items[0].id}`)).follow_up_of_id).toBe(original.id);
});

test("public replies cross roles while internal notes stay out of requester views and search", async ({ page, request }) => {
  const created = await createTicket(request, unique("conversation"));
  const publicText = unique("public reply");
  const privateText = unique("staff secret");
  await openTicket(page, "Jo", created.title);
  await page.getByLabel("Write a public reply").fill(publicText);
  await page.getByRole("button", { name: "Post reply", exact: true }).click();
  await expect(page.getByRole("region", { name: "Public replies" }).getByText(publicText, { exact: true })).toBeVisible();
  await page.getByLabel("Write an internal note").fill(privateText);
  await page.getByRole("button", { name: "Add internal note" }).click();
  await expect(page.getByRole("region", { name: "Internal notes" }).getByText(privateText, { exact: true })).toBeVisible();
  await openTicket(page, "Maya", created.title);
  await expect(page.getByRole("region", { name: "Public replies" })).toContainText(publicText);
  await expect(page.getByText(privateText, { exact: true })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Internal notes" })).toHaveCount(0);
  expect((await api(request, "Maya", `tickets?q=${encodeURIComponent(privateText)}`)).total).toBe(0);
  expect((await request.get(`/api/local/tickets/${created.id}/internal-notes`, { headers: headers("Maya") })).status()).toBe(403);
});

test("lost reply response retains draft and retry posts exactly once", async ({ page, request }) => {
  const created = await createTicket(request, unique("reply retry"));
  const text = unique("retry-safe reply");
  await openTicket(page, "Maya", created.title);
  const keys: string[] = [];
  await page.route(`**/api/local/tickets/${created.id}/comments`, async route => {
    keys.push(route.request().postDataJSON().request_id);
    const response = await route.fetch();
    if (keys.length === 1) await route.abort("failed");
    else await route.fulfill({ response });
  });
  await page.getByLabel("Write a public reply").fill(text);
  await page.getByRole("button", { name: "Post reply", exact: true }).click();
  await expect(page.getByText(/Your text is saved here/)).toBeVisible();
  await expect(page.getByLabel("Write a public reply")).toHaveValue(text);
  await page.getByRole("button", { name: "Post reply", exact: true }).click();
  await expect(page.getByText("Reply posted.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Write a public reply")).toHaveValue("");
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBe(keys[1]);
  expect((await api(request, "Maya", `tickets/${created.id}/comments`)).items).toHaveLength(1);
});

test("reply pagination reaches older messages and refresh returns to newest", async ({ page, request }) => {
  const created = await createTicket(request, unique("reply pages"));
  for (let i = 0; i < 26; i++) await api(request, "Maya", `tickets/${created.id}/comments`, "POST", { body: `Fictional reply ${i}`, request_id: randomUUID() });
  await openTicket(page, "Maya", created.title);
  const replies = page.getByRole("region", { name: "Public replies" });
  await expect(replies.getByText("Fictional reply 25", { exact: true })).toBeVisible();
  await replies.getByRole("button", { name: "Older replies" }).click();
  await expect(replies.getByText("Fictional reply 0", { exact: true })).toBeVisible();
  await expect(replies.getByRole("button", { name: "Older replies" })).toBeDisabled();
  await replies.getByRole("button", { name: "Refresh replies" }).click();
  await expect(replies.getByText("Fictional reply 25", { exact: true })).toBeVisible();
});

test("attachment upload and download preserve bytes and enforce requester scope", async ({ page, request }, testInfo) => {
  const created = await createTicket(request, unique("attachments"));
  // Minimal classic-xref PDF accepted by the documented structural screen.
  const bytes = Buffer.from("%PDF-1.4\nxref\n0 1\n0000000000 65535 f \ntrailer\n<< /Size 1 >>\nstartxref\n9\n%%EOF\n");
  await openTicket(page, "Maya", created.title);
  await page.getByLabel("Upload evidence").setInputFiles({ name: "fictional-evidence.pdf", mimeType: "application/pdf", buffer: bytes });
  await page.getByRole("button", { name: "Upload attachment", exact: true }).click();
  await expect(page.getByText("Attachment uploaded.", { exact: true })).toBeVisible();
  const attachment = (await api(request, "Maya", `tickets/${created.id}/attachments`)).items[0];
  const downloadPath = `/api/local/tickets/${created.id}/attachments/${attachment.id}/download`;
  expect((await request.get(downloadPath, { headers: headers("Leo") })).status()).toBe(404);
  const downloaded = page.waitForEvent("download");
  await page.getByRole("region", { name: "Attachments" }).getByRole("button", { name: "Download", exact: true }).click();
  const download = await downloaded;
  expect(download.suggestedFilename()).toBe("fictional-evidence.pdf");
  const path = testInfo.outputPath("fictional-evidence.pdf");
  await download.saveAs(path);
  expect(readFileSync(path)).toEqual(bytes);
  await closeTicket(request, created.id);
  await openTicket(page, "Maya", created.title);
  await expect(page.getByLabel("Upload evidence")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Attachments" }).getByRole("button", { name: "Download", exact: true })).toBeEnabled();
});

test("attachments reject empty, oversized, disallowed and disguised files", async ({ page, request }) => {
  const created = await createTicket(request, unique("bad files"));
  await openTicket(page, "Maya", created.title);
  const input = page.getByLabel("Upload evidence");
  for (const [name, buffer] of [["bad.txt", Buffer.from("no")], ["empty.pdf", Buffer.alloc(0)], ["large.pdf", Buffer.alloc(5 * 1024 * 1024 + 1)]] as const) {
    await input.setInputFiles({ name, mimeType: "application/octet-stream", buffer });
    await page.getByRole("button", { name: "Upload attachment", exact: true }).click();
    await expect(page.getByText(/Choose a nonempty PNG/)).toBeVisible();
  }
  await input.setInputFiles({ name: "disguised.png", mimeType: "image/png", buffer: Buffer.from("fictional text is not a PNG") });
  await page.getByRole("button", { name: "Upload attachment", exact: true }).click();
  await expect(page.getByText("Choose a valid PNG, JPEG or PDF file that matches its extension.", { exact: true })).toBeVisible();
  expect((await api(request, "Maya", `tickets/${created.id}/attachments`)).items).toEqual([]);
});

test("two browser sessions detect stale updates and keep the public resolution draft", async ({ page, context, request }) => {
  const created = await createTicket(request, unique("conflict"));
  await act(request, "Jo", created.id, "claim");
  await act(request, "Jo", created.id, "start");
  await openTicket(page, "Jo", created.title);
  const draft = "Fictional resolution draft must survive a conflict.";
  await page.getByLabel("Public resolution", { exact: true }).fill(draft);
  const other = await context.newPage();
  await openTicket(other, "Ari", created.title);
  await other.getByLabel("Set priority").selectOption("low");
  await other.getByRole("button", { name: "Save priority", exact: true }).click();
  await expect(other.getByText("Priority updated.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Resolve and close", exact: true }).click();
  await expect(page.getByText("The ticket changed. Review its updated details before trying again.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Public resolution", { exact: true })).toHaveValue(draft);
  await page.getByRole("button", { name: "Resolve and close", exact: true }).click();
  await expect(page.getByText("Ticket resolved and closed.", { exact: true })).toBeVisible();
});

test("admin assigns and reassigns across teams without changing routing or SLA; audit records actors", async ({ page, request }) => {
  const created = await createTicket(request, unique("assignment"));
  await act(request, "Ari", created.id, "priority", { priority: "high" });
  const before = await api(request, "Ari", `tickets/${created.id}`);
  await openTicket(page, "Ari", created.title);
  await page.getByLabel("Support agent", { exact: true }).selectOption(ids.Kim);
  await page.getByRole("button", { name: "Assign ticket", exact: true }).click();
  await expect(page.getByText("Ticket assignment saved.", { exact: true })).toBeVisible();
  expect((await api(request, "Kim", `tickets/${created.id}`)).assignee_id).toBe(ids.Kim);
  await expect(page.getByRole("region", { name: "Audit history", exact: true })).toContainText("Assigned by Ari");
  await page.getByLabel("Support agent", { exact: true }).selectOption(ids.Jo);
  await page.getByRole("button", { name: "Reassign ticket", exact: true }).click();
  await expect(page.getByRole("region", { name: "Audit history", exact: true })).toContainText("Reassigned by Ari");
  expect((await request.get(`/api/local/tickets/${created.id}`, { headers: headers("Kim") })).status()).toBe(404);
  const after = await api(request, "Ari", `tickets/${created.id}`);
  expect(after.due_at).toBe(before.due_at);
  expect(after.status).toBe(before.status);
  expect(after.assignee_id).toBe(ids.Jo);
});

test("admin archive confirmation can be cancelled, archive hides ticket and restore preserves history", async ({ page, request }) => {
  const created = await createTicket(request, unique("archive"));
  await closeTicket(request, created.id);
  await openTicket(page, "Ari", created.title);
  page.once("dialog", dialog => dialog.dismiss());
  await page.getByRole("button", { name: "Archive ticket", exact: true }).click();
  await expect(page.getByRole("heading", { name: created.title, exact: true })).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Archive ticket", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Archived tickets", exact: true })).toBeVisible();
  expect((await request.get(`/api/local/tickets/${created.id}`, { headers: headers("Maya") })).status()).toBe(404);
  const row = page.getByRole("row").filter({ hasText: created.title });
  await expect(row).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  await row.getByRole("button", { name: "Restore ticket", exact: true }).click();
  await expect(page.getByText(`Restored "${created.title}".`, { exact: true })).toBeVisible();
  await expect(row).toHaveCount(0);
  await openTicket(page, "Maya", created.title);
  await expect(page.getByRole("region", { name: "Resolution history" })).toContainText("Fictional issue fixed");
  expect((await api(request, "Maya", `tickets/${created.id}`)).status).toBe("closed");
});

test("account directory searches, reviews, cancels, deactivates and restores access with audit", async ({ page, request }) => {
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage accounts", exact: true }).click();
  await page.getByLabel("Find by name").fill("Maya");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("rowheader", { name: "Maya", exact: true })).toBeVisible();
  await expect(page.getByRole("rowheader", { name: "Leo", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Manage Maya", exact: true }).click();
  const details = page.getByRole("region", { name: "Maya", exact: true });
  await details.getByRole("combobox", { name: "Account status", exact: true }).selectOption("inactive");
  await details.getByRole("button", { name: "Review change", exact: true }).click();
  await details.getByRole("button", { name: "Cancel", exact: true }).click();
  expect((await request.get("/api/local/me", { headers: headers("Maya") })).status()).toBe(200);
  try {
    await details.getByRole("button", { name: "Review change", exact: true }).click();
    await details.getByRole("button", { name: "Confirm change", exact: true }).click();
    await expect(page.getByText("Access saved for Maya.", { exact: true })).toBeVisible();
    expect((await request.get("/api/local/me", { headers: headers("Maya") })).status()).toBe(403);
    await details.getByRole("combobox", { name: "Account status", exact: true }).selectOption("active");
    await details.getByRole("button", { name: "Review change", exact: true }).click();
    await details.getByRole("button", { name: "Confirm change", exact: true }).click();
    await expect(details.getByText("Account status: Inactive → Active", { exact: true })).toBeVisible();
    expect((await request.get("/api/local/me", { headers: headers("Maya") })).status()).toBe(200);
  } finally {
    const directory = await api(request, "Ari", "admin/accounts?q=Maya");
    const maya = directory.items[0];
    if (!maya.is_active) await api(request, "Ari", `admin/accounts/${ids.Maya}`, "PATCH", { version: maya.version, role: "requester", is_active: true });
  }
});

test("last administrator cannot deactivate their own account", async ({ page }) => {
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage accounts", exact: true }).click();
  await page.getByRole("button", { name: "Manage Ari", exact: true }).click();
  await page.getByRole("combobox", { name: "Account status", exact: true }).selectOption("inactive");
  await page.getByRole("button", { name: "Review change", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: /last active admin/i })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Manage accounts", exact: true })).toBeVisible();
});

test("account role changes immediately affect API permissions and can be reversed", async ({ page, request }) => {
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage accounts", exact: true }).click();
  await page.getByRole("button", { name: "Manage Leo", exact: true }).click();
  const details = page.getByRole("region", { name: "Leo", exact: true });
  try {
    await details.getByRole("combobox", { name: "Role", exact: true }).selectOption("agent");
    await details.getByRole("button", { name: "Review change", exact: true }).click();
    await details.getByRole("button", { name: "Confirm change", exact: true }).click();
    await expect(page.getByText("Access saved for Leo.", { exact: true })).toBeVisible();
    expect((await api(request, "Leo", "me")).role).toBe("agent");
    await details.getByRole("combobox", { name: "Role", exact: true }).selectOption("requester");
    await details.getByRole("button", { name: "Review change", exact: true }).click();
    await details.getByRole("button", { name: "Confirm change", exact: true }).click();
    await expect(details.getByText("Role: Agent → Requester", { exact: true })).toBeVisible();
    expect((await api(request, "Leo", "me")).role).toBe("requester");
  } finally {
    const leo = (await api(request, "Ari", "admin/accounts?q=Leo")).items[0];
    if (leo.role !== "requester") await api(request, "Ari", `admin/accounts/${ids.Leo}`, "PATCH", { version: leo.version, role: "requester", is_active: true });
  }
});

test("admin creates, renames and deactivates a team; membership changes are audited", async ({ page }) => {
  const name = unique("team");
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage teams", exact: true }).click();
  await page.getByRole("button", { name: "New team", exact: true }).click();
  await page.getByLabel("Team name", { exact: true }).fill(name);
  await page.getByRole("button", { name: "Review new team" }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText(`Saved ${name}.`, { exact: true })).toBeVisible();
  await page.getByLabel("Add an active agent").selectOption(ids.Jo);
  await page.getByRole("button", { name: "Review addition" }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByRole("region", { name: "Team members table" }).getByRole("rowheader", { name: "Jo", exact: true })).toBeVisible();
  await expect(page.getByText("Added Jo to team", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Remove Jo", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText("Removed Jo from team", { exact: true })).toBeVisible();
  await page.getByLabel("Team name", { exact: true }).fill(`${name} renamed`);
  await page.getByRole("combobox", { name: "Team status", exact: true }).selectOption("false");
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText(`Saved ${name} renamed.`, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await page.getByLabel("Find team", { exact: true }).fill(name);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: `${name} renamed` })).toContainText("Inactive");
});

test("team deactivation is blocked while active categories route to it", async ({ page }) => {
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage teams", exact: true }).click();
  await page.getByRole("button", { name: "Manage Hardware", exact: true }).click();
  await page.getByRole("combobox", { name: "Team status", exact: true }).selectOption("false");
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(/categor/i);
  await expect(page.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "Hardware", exact: true }) })).toContainText("Active");
});

test("category create, reroute, deactivate and reactivate control future submissions with audit", async ({ page, request }) => {
  const name = unique("category");
  await signIn(page, "Ari");
  await page.getByRole("button", { name: "Manage categories", exact: true }).click();
  await page.getByRole("button", { name: "New category", exact: true }).click();
  await page.getByLabel("Category name", { exact: true }).fill(name);
  await page.getByRole("combobox", { name: "Routing team", exact: true }).selectOption(ids.hardwareTeam);
  await page.getByRole("button", { name: "Review new category" }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText(`Saved ${name}.`, { exact: true })).toBeVisible();
  const category = (await api(request, "Ari", `admin/categories?q=${encodeURIComponent(name)}`)).items[0];
  const before = await createTicket(request, unique("old routing"), "Maya", category.id);
  await page.getByRole("combobox", { name: "Routing team", exact: true }).selectOption(ids.networkTeam);
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText("Routing: Hardware → Network", { exact: true })).toBeVisible();
  const after = await createTicket(request, unique("new routing"), "Maya", category.id);
  expect((await api(request, "Ari", `tickets?team_id=${ids.hardwareTeam}&q=${encodeURIComponent(before.title)}`)).total).toBe(1);
  expect((await api(request, "Ari", `tickets?team_id=${ids.networkTeam}&q=${encodeURIComponent(after.title)}`)).total).toBe(1);
  await page.getByRole("combobox", { name: "Category status", exact: true }).selectOption("false");
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText("Status: Active → Inactive", { exact: true })).toBeVisible();
  expect((await api(request, "Maya", "categories")).some((c: { id: string }) => c.id === category.id)).toBe(false);
  await page.getByRole("combobox", { name: "Category status", exact: true }).selectOption("true");
  await page.getByLabel("Category name", { exact: true }).fill(`${name} renamed`);
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await page.getByRole("button", { name: "Confirm change", exact: true }).click();
  await expect(page.getByText(`Saved ${name} renamed.`, { exact: true })).toBeVisible();
  expect((await api(request, "Maya", "categories")).some((c: { id: string }) => c.id === category.id)).toBe(true);
});

test("all admin count cards reconcile with filtered queue totals", async ({ page, request }) => {
  const created = await createTicket(request, unique("counts"));
  await act(request, "Ari", created.id, "priority", { priority: "normal" });
  await signIn(page, "Ari");
  for (const key of ["total", "open", "in_progress", "closed", "overdue", "high", "normal", "low", "awaiting_triage"]) {
    const card = page.locator(`[data-count="${key}"]`);
    await expect(card).toBeEnabled();
    const count = await card.locator("strong").innerText();
    await card.click();
    await expect(page.locator(".ticket-count strong")).toHaveText(count);
  }
});

test("due-soon reminders are idempotent and their ticket links work", async ({ page, request }) => {
  const created = await createTicket(request, unique("reminder"));
  await act(request, "Jo", created.id, "claim");
  await act(request, "Jo", created.id, "priority", { priority: "high" });
  ageTicket(created.id, "reminder");
  await signIn(page, "Jo");
  const reminders = page.getByRole("region", { name: "Deadline reminders", exact: true });
  await reminders.getByRole("button", { name: "Check for reminders", exact: true }).click();
  await expect(reminders.getByText("1 new reminder.", { exact: true })).toBeVisible();
  await reminders.getByRole("button", { name: "Check for reminders", exact: true }).click();
  await expect(reminders.getByText("No new reminders.", { exact: true })).toBeVisible();
  await reminders.getByRole("button", { name: created.title, exact: true }).click();
  await expect(page.getByRole("heading", { name: created.title, exact: true })).toBeVisible();
});

test("scheduled overdue escalations appear for admin and overdue filter locates the ticket", async ({ page, request }) => {
  const created = await createTicket(request, unique("escalation"));
  await act(request, "Ari", created.id, "priority", { priority: "high" });
  ageTicket(created.id, "overdue");
  fixtureSql("SET ROLE helpdesk_app; SELECT public.run_scheduled_deadline_escalations();");
  await signIn(page, "Ari");
  const escalations = page.getByRole("region", { name: "Overdue escalations", exact: true });
  await escalations.getByRole("button", { name: created.title, exact: true }).click();
  await expect(page.getByRole("heading", { name: created.title, exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Back to tickets", exact: true }).click();
  await page.getByRole("button", { name: "Overdue only", exact: true }).click();
  await expect(page).toHaveURL(/overdue_only=true/);
  await expect(ticket(page, created.title)).toBeVisible();
});

test("admin teams, categories, details and archive pass mobile reflow and axe checks", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await signIn(page, "Ari");
  for (const [screen, manage] of [["Manage teams", "Manage Hardware"], ["Manage categories", "Manage Hardware"], ["Archived tickets", ""]]) {
    await page.getByRole("button", { name: screen, exact: true }).click();
    await expect(page.getByRole("heading", { name: screen, exact: true })).toBeVisible();
    if (manage) await page.getByRole("button", { name: manage, exact: true }).click();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
    const { violations } = await new AxeBuilder({ page }).exclude("nextjs-portal")
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    expect(violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) })), screen).toEqual([]);
    await page.getByRole("button", { name: screen === "Archived tickets" ? "Back to tickets" : "Back to ticket queue", exact: true }).click();
  }
});

test("ticket activity timeline summarizes changes, expands technical details, pages and stays admin-only", async ({ page, request }) => {
  const created = await createTicket(request, unique("timeline"));
  const auditPath = `/api/local/tickets/${created.id}/audit`;
  // Keep the outage active until observed; React may abort and repeat an initial fetch.
  let auditUnavailable = true;
  await page.route(url => url.pathname === auditPath, route => auditUnavailable ? route.fulfill({
    status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Audit storage is unavailable." }),
  }) : route.continue());
  await openTicket(page, "Ari", created.title);
  const audit = page.getByRole("region", { name: "Audit history", exact: true });
  await expect(audit.getByRole("alert")).toHaveText("Audit storage is unavailable.");
  auditUnavailable = false;
  await audit.getByRole("button", { name: "Retry audit history" }).click();
  await expect(audit.getByText("No audit events on this page.")).toBeVisible();

  await act(request, "Ari", created.id, "assign", { assignee_id: ids.Jo });
  for (let index = 0; index < 25; index++) {
    await act(request, "Ari", created.id, "priority", { priority: index % 2 === 0 ? "high" : "low" });
  }
  await openTicket(page, "Ari", created.title);
  const events = audit.getByRole("listitem");
  await expect(events).toHaveCount(25);
  await expect(events.first()).toContainText("Changed priority by Ari");
  await expect(events.first().getByText("Low", { exact: true })).toBeVisible();
  await expect(events.first().getByText("High", { exact: true })).toBeVisible();
  await expect(events.first().locator("time")).toHaveAttribute("datetime", /T/);
  const technical = events.first().locator("details");
  await expect(technical.locator("pre")).not.toBeVisible();
  await technical.locator("summary").focus();
  await technical.locator("summary").press("Enter");
  await expect(technical.locator("pre")).toBeVisible();
  await expect(technical.locator("pre")).toContainText('"priority"');
  await audit.getByRole("button", { name: "Next" }).click();
  await expect(events).toHaveCount(1);
  await expect(events.first()).toContainText("Assigned by Ari");
  await expect(events.first().getByText("Unassigned", { exact: true })).toBeVisible();
  await expect(events.first().getByText("Jo", { exact: true })).toBeVisible();
  await expect(events.first().locator("pre")).not.toBeVisible();
  await audit.getByRole("button", { name: "Previous" }).click();
  await expect(events).toHaveCount(25);

  await openTicket(page, "Maya", created.title);
  await expect(audit).toHaveCount(0);
  expect((await request.get(auditPath, { headers: headers("Maya") })).status()).toBe(403);
  await openTicket(page, "Jo", created.title);
  await expect(audit).toHaveCount(0);
  expect((await request.get(auditPath, { headers: headers("Jo") })).status()).toBe(403);
});
