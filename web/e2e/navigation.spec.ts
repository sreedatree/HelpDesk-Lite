import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { api, fixtureSql, ids, headers } from "./feature-helpers";
import { signIn, ticket, token } from "./helpers";

test("dedicated ticket route preserves session, filters, sort and keyboard return", async ({ page }) => {
  await signIn(page, "Maya");
  await page.getByRole("button", { name: "Tickets", exact: true }).click();
  await expect(page).toHaveURL(/\/tickets$/);
  await page.getByRole("searchbox", { name: "Search tickets" }).fill("Printer");
  await page.getByLabel("Sort by", { exact: true }).selectOption("title_asc");
  await expect(page).toHaveURL(/q=Printer/);
  const queueURL = page.url();
  await ticket(page, "Printer paper jam").click();
  await expect(page).toHaveURL(/\/tickets\/50000000-0000-4000-8000-000000000003$/);
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Ticket list" })).toHaveCount(0);
  await expect(page.getByLabel("Local Swagger token")).toHaveCount(0);
  await page.getByRole("button", { name: "Back to tickets" }).click();
  await expect(page).toHaveURL(queueURL);
  await expect(ticket(page, "Printer paper jam")).toBeFocused();
  await expect(page.getByLabel("Sort by", { exact: true })).toHaveValue("title_asc");
  await ticket(page, "Printer paper jam").click();
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(queueURL);
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
});

test("direct ticket links reauthenticate and enforce ownership; switching accounts clears protected UI", async ({ page }) => {
  const path = "/tickets/50000000-0000-4000-8000-000000000003";
  await page.goto(path);
  await expect(page.getByLabel("Local Swagger token")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toHaveCount(0);
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toBeVisible();
  await page.getByRole("button", { name: "Switch account" }).click();
  await expect(page).toHaveURL("http://127.0.0.1:13001/");
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toHaveCount(0);
  await page.goto(path);
  await page.getByLabel("Local Swagger token").fill(token("Leo"));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This ticket is unavailable.");
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toHaveCount(0);
});

test("sidebar collapses, connects dashboard and settings, and admin destinations stay role restricted", async ({ page }) => {
  await signIn(page, "Maya");
  await page.getByRole("button", { name: "Collapse navigation" }).click();
  await expect(page.getByRole("button", { name: "Expand navigation" })).toHaveAttribute("aria-expanded", "false");
  await page.getByRole("button", { name: "Expand navigation" }).click();
  await page.getByRole("button", { name: "Dashboard", exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByText("Role: requester")).toBeVisible();
  await expect(page.getByRole("button", { name: "Manage accounts" })).toHaveCount(0);
  await page.goto("/admin/accounts");
  await page.getByLabel("Local Swagger token").fill(token("Maya"));
  await page.getByRole("button", { name: "View tickets" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("This page is not available to your account.");
  await expect(page.getByRole("heading", { name: "Manage accounts" })).toHaveCount(0);
});

// Slow route loading must not let a pending search overwrite the destination.
test("opening a visible ticket while search is pending survives slow route navigation", async ({ page }) => {
  await signIn(page, "Maya");
  const path = "/tickets/50000000-0000-4000-8000-000000000003";
  await page.route(url => url.pathname === path, async route => {
    // Model a slow server response, longer than the queue's 250 ms debounce.
    await new Promise(resolve => setTimeout(resolve, 750));
    await route.continue();
  });
  const row = ticket(page, "Printer paper jam");
  await expect(row).toBeVisible();
  await page.getByRole("searchbox", { name: "Search tickets" }).fill("Printer");
  await row.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${path}$`));
  await expect(page.getByRole("heading", { name: "Printer paper jam" })).toBeVisible();
  await page.getByRole("button", { name: "Back to tickets" }).click();
  await expect(row).toBeVisible();
  await expect(row).toBeFocused();
  await page.getByRole("searchbox", { name: "Search tickets" }).fill("Printer");
  await expect(page).toHaveURL(/q=Printer/);
});


test("appearance preferences persist across navigation, refresh and independent account sign-in", async ({ page, request }) => {
  const defaults = { theme: "system", density: "comfortable", sidebar_collapsed: false };
  const path = "me/preferences";
  await api(request, "Maya", path, "PATCH", defaults);
  await api(request, "Leo", path, "PATCH", defaults);
  try {
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await signIn(page, "Maya");
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    const workspace = page.locator(".workspace");
    const settings = page.getByRole("region", { name: "Appearance" });
    await settings.getByRole("radio", { name: "Dark", exact: true }).check();
    await expect(settings.getByRole("status")).toHaveText("Preferences saved.");
    await expect(workspace).toHaveAttribute("data-theme", "dark");
    await expect(workspace).toHaveCSS("color-scheme", "dark");
    await settings.getByLabel("Display density").selectOption("compact");
    await expect(settings.getByRole("status")).toHaveText("Preferences saved.");
    await settings.getByLabel("Collapse sidebar").check();
    await expect(settings.getByRole("status")).toHaveText("Preferences saved.");
    await expect(workspace).toHaveAttribute("data-density", "compact");
    await expect(workspace).toHaveAttribute("data-collapsed", "true");
    await page.setViewportSize({ width: 320, height: 750 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze()).violations).toEqual([]);
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.getByRole("button", { name: "Tickets", exact: true }).click();
    await expect(workspace).toHaveAttribute("data-theme", "dark");
    await ticket(page, "Printer paper jam").click();
    await expect(page.getByRole("heading", { name: "Printer paper jam" })).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze()).violations).toEqual([]);
    await page.getByRole("button", { name: "Back to tickets" }).click();
    await expect(page).toHaveURL(/\/tickets$/);
    await page.reload();
    await page.getByLabel("Local Swagger token").fill(token("Maya"));
    await page.getByRole("button", { name: "View tickets" }).click();
    await expect(workspace).toHaveAttribute("data-theme", "dark");
    await expect(workspace).toHaveAttribute("data-density", "compact");
    await expect(workspace).toHaveAttribute("data-collapsed", "true");
    await page.getByRole("button", { name: "Switch account" }).click();
    await expect(page).toHaveURL("http://127.0.0.1:13001/");
    await page.getByLabel("Local Swagger token").fill(token("Leo"));
    await page.getByRole("button", { name: "View tickets" }).click();
    await expect(workspace).toHaveAttribute("data-theme", "system");
    await expect(workspace).toHaveAttribute("data-density", "comfortable");
    await expect(workspace).toHaveAttribute("data-collapsed", "false");
    await page.emulateMedia({ colorScheme: "dark" });
    await expect(workspace).toHaveCSS("color-scheme", "dark");
    await page.getByRole("button", { name: "Toggle theme (light or dark mode)" }).click();
    await expect(workspace).toHaveAttribute("data-theme", "light");
    await expect(workspace).toHaveCSS("color-scheme", "light");
    await expect.poll(async () => (await api(request, "Leo", path)).theme).toBe("light");
    expect(await api(request, "Maya", path)).toEqual({ theme: "dark", density: "compact", sidebar_collapsed: true });
  } finally {
    await api(request, "Maya", path, "PATCH", defaults);
    await api(request, "Leo", path, "PATCH", defaults);
  }
});

test("preference API and database isolate owners even from administrators", async ({ request }) => {
  const path = "me/preferences";
  const defaults = { theme: "system", density: "comfortable", sidebar_collapsed: false };
  try {
    await api(request, "Maya", path, "PATCH", { theme: "dark" });
    await api(request, "Ari", path, "PATCH", { theme: "light" });
    expect((await request.get(`/api/local/${path}`)).status()).toBe(401);
    expect((await request.patch(`/api/local/${path}`, { headers: headers("Ari"), data: { user_id: ids.Maya, theme: "light" } })).status()).toBe(422);
    const result = fixtureSql(`BEGIN;
      SET LOCAL ROLE helpdesk_app;
      SELECT set_config('app.user_id', '', true);
      SELECT 'unsigned-visible=' || count(*) FROM public.workspace_preferences;
      SELECT set_config('app.user_id', '${ids.Ari}', true);
      SELECT set_config('app.role', 'admin', true);
      SELECT 'other-visible=' || count(*) FROM public.workspace_preferences WHERE user_id = '${ids.Maya}';
      WITH changed AS (UPDATE public.workspace_preferences SET theme = 'light' WHERE user_id = '${ids.Maya}' RETURNING user_id)
        SELECT 'other-updated=' || count(*) FROM changed;
      SELECT 'own-visible=' || count(*) FROM public.workspace_preferences WHERE user_id = '${ids.Ari}';
      DO $$ BEGIN
        INSERT INTO public.workspace_preferences(user_id) VALUES ('${ids.Kim}');
        RAISE EXCEPTION 'Unexpected foreign preference insert';
      EXCEPTION WHEN insufficient_privilege THEN NULL; END $$;
      ROLLBACK;`);
    expect(result).toContain("unsigned-visible=0");
    expect(result).toContain("other-visible=0");
    expect(result).toContain("other-updated=0");
    expect(result).toContain("own-visible=1");
    expect((await api(request, "Maya", path)).theme).toBe("dark");
  } finally {
    await api(request, "Maya", path, "PATCH", defaults);
    await api(request, "Ari", path, "PATCH", defaults);
  }
});
