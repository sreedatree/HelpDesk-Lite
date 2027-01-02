import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn, ticket, token } from "./helpers";

async function checkAccessibility(page: Page, screen: string) {
  const { violations } = await new AxeBuilder({ page })
    // The Next.js developer overlay is not shipped to users.
    .exclude("nextjs-portal")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(violations.map(({ id, impact, nodes }) => ({
    id, impact, targets: nodes.map(node => node.target),
  })), screen).toEqual([]);
}

async function checkReflow(page: Page) {
  const layout = await page.evaluate(() => ({
    pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    pageOverflowElements: [...document.querySelectorAll<HTMLElement>("main *")]
      .filter(el => {
        const bounds = el.getBoundingClientRect();
        const position = getComputedStyle(el).position;
        return bounds.width > 0 && bounds.right > document.documentElement.clientWidth + 1 &&
          (!el.closest(".table-scroll") || position === "absolute" || position === "fixed");
      })
      .slice(0, 12)
      .map(el => ({ tag: el.tagName, classes: el.getAttribute("class"),
        right: Math.round(el.getBoundingClientRect().right),
        offsetParent: el.offsetParent?.getAttribute("class") })),
    clippedPanels: [...document.querySelectorAll<HTMLElement>("main .panel")].filter(
      panel => panel.scrollWidth > panel.clientWidth + 1,
    ).map(panel => {
      const bounds = panel.getBoundingClientRect();
      return {
        panel: panel.className,
        width: panel.clientWidth,
        scrollWidth: panel.scrollWidth,
        overflowingElements: [...panel.querySelectorAll<HTMLElement>("*")]
          .filter(el => !el.closest(".table-scroll, .sr-only") &&
            el.getBoundingClientRect().width > 0 &&
            (el.getBoundingClientRect().right > bounds.right + 1 || el.scrollWidth > el.clientWidth + 1))
          .slice(0, 10)
          .map(el => ({ tag: el.tagName, classes: el.getAttribute("class"), width: el.clientWidth, scrollWidth: el.scrollWidth })),
      };
    }),
  }));
  expect(layout.pageOverflow, `Page must not scroll sideways: ${JSON.stringify(layout.pageOverflowElements)}`).toBeLessThanOrEqual(1);
  expect(layout.clippedPanels, "Panels must not clip overflowing controls").toEqual([]);
}

test("320px requester queue supports keyboard navigation and contained table scrolling", async ({ page, browserName }) => {
  // macOS WebKit uses Option-Tab to include links in keyboard traversal.
  const tabKey = browserName === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab";
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/");
  await expect(page.getByLabel("Local Swagger token")).toBeEnabled();
  const skip = page.getByRole("link", { name: "Skip to main content" });
  await page.keyboard.press(tabKey);
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await page.keyboard.press(tabKey);
  await expect(page.getByLabel("Local Swagger token")).toBeFocused();
  await page.keyboard.insertText(token("Maya"));
  await page.keyboard.press("Enter");
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();
  await checkReflow(page);

  const table = page.getByRole("region", { name: "Ticket results table" });
  await expect.poll(() => table.evaluate(el => el.scrollWidth - el.clientWidth)).toBeGreaterThan(0);
  await table.focus();
  await expect(table).toBeFocused();
  await expect(table).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => table.evaluate(el => el.scrollLeft)).toBeGreaterThan(0);
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => table.evaluate(el => el.scrollLeft)).toBe(0);
  await page.keyboard.press(tabKey);
  await expect(ticket(page, "Lab network adapter")).toHaveCount(0);
  await expect(page.locator(".table-scroll button:focus")).toHaveCount(1);

  await page.getByRole("button", { name: "Date range" }).click();
  await expect(page.getByLabel("From", { exact: true })).toBeVisible();
  await checkReflow(page);
  const search = page.getByRole("searchbox", { name: "Search tickets" });
  const box = await search.boundingBox();
  expect(box?.height).toBeGreaterThanOrEqual(44);
});

test("requester sign-in, queue, new ticket and ticket detail have no detected WCAG A/AA violations", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByLabel("Local Swagger token")).toBeVisible();
  await checkReflow(page);
  await checkAccessibility(page, "Local sign-in");

  await signIn(page, "Maya");
  await expect(ticket(page, "Printer paper jam")).toBeVisible();
  await checkAccessibility(page, "Requester queue");

  const newTicket = page.getByRole("button", { name: "New Ticket" });
  await newTicket.click();
  await expect(page.getByRole("heading", { name: "New Ticket" })).toBeFocused();
  await expect(page.getByRole("form", { name: "New Ticket" }).getByRole("combobox", { name: "Category", exact: true })).toBeEnabled();
  await checkReflow(page);
  await checkAccessibility(page, "New ticket form");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(newTicket).toBeFocused();

  const printer = ticket(page, "Printer paper jam");
  await printer.click();
  await expect(page.getByText("No replies yet.")).toBeVisible();
  await expect(page.getByText("No attachments yet.")).toBeVisible();
  await checkReflow(page);
  await checkAccessibility(page, "Requester ticket details");
  await page.getByRole("button", { name: "Back to tickets" }).click();
  await expect(printer).toBeFocused();
});

test("agent staff-note view reflows and has no detected WCAG A/AA violations", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await signIn(page, "Jo");
  await ticket(page, "Printer paper jam").click();
  await expect(page.getByText("No notes yet.")).toBeVisible();
  await expect(page.getByText("No attachments yet.")).toBeVisible();
  await checkReflow(page);
  await checkAccessibility(page, "Agent ticket with internal notes");
});

test("admin dashboard and directory support tablet and mobile layouts and keyboard focus", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  await signIn(page, "Ari");
  await expect(page.getByRole("button", { name: "Total tickets 4", exact: true })).toBeEnabled();
  await expect(ticket(page, "Wi-Fi offline")).toBeVisible();
  await checkReflow(page);
  await checkAccessibility(page, "Admin dashboard");

  await page.setViewportSize({ width: 320, height: 800 });
  await checkReflow(page);
  const manage = page.getByRole("button", { name: "Manage accounts" });
  await manage.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Manage accounts" })).toBeVisible();
  await expect(page.getByRole("main")).toBeFocused();
  await expect(page.getByRole("rowheader", { name: "Maya", exact: true })).toBeVisible();
  await checkReflow(page);
  await checkAccessibility(page, "Admin account directory");
  const directoryTable = page.getByRole("region", { name: "Accounts table" });
  await expect.poll(() => directoryTable.evaluate(el => el.scrollWidth - el.clientWidth)).toBeGreaterThan(0);
  await directoryTable.getByRole("button", { name: "Manage Maya", exact: true }).focus();
  await expect(directoryTable.getByRole("button", { name: "Manage Maya", exact: true })).toBeFocused();
  await checkReflow(page);
  await page.getByRole("button", { name: "Back to ticket queue" }).click();
  await expect(page.getByRole("heading", { name: "Admin Queue" })).toBeVisible();
  await expect(page.getByRole("main")).toBeFocused();
});
