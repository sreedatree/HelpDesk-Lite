# Phase 7.6 | Responsive layout and accessibility baseline

## Scope

Improve the existing interface without changing ticket permissions, API contracts,
identity settings, database tables, or the visual design concept. The first
acceptance scope is the native HTML demo interface (Kendo disabled).

- Reflow the existing layouts at narrow widths. The page should scroll vertically;
  wide data tables retain their column semantics and scroll horizontally inside
  their own named, keyboard-focusable region.
- Improve control sizing (44px minimum for standard buttons, inputs and selects
  at narrow widths), text wrapping, and input border contrast. Focus indicators
  remain visible, including inside scrollable tables.
- Add a visible-on-focus skip link to the main content. When the admin queue
  changes to an administrative view and back, focus moves to the main content.
  The existing new ticket and detail focus restoration is preserved.
- Keep status text, native labels and original role boundaries. No new mutations
  are performed by the accessibility tests.

## Automated checks

The disposable Docker/browser suite contains 38 scenarios per selected engine.
Four are the baseline accessibility/reflow scenarios below; an additional
workflow scenario scans mobile team/category details and the archive. The suite
also includes functional regressions and ticket/admin mutation tests.

| Scenario | Coverage |
| --- | --- |
| 320px requester | Keyboard skip link, sign-in, scrollable ticket results, calendar controls, minimum search height and no horizontal page overflow |
| 390px requester | axe-core scan of sign-in, queue, new-ticket form and details; focus restoration; panel reflow |
| 320px agent | Staff-note view, attachment section and reflow; axe-core scan |
| 768px and 320px admin | Dashboard, narrow directory, keyboard view transition and axe-core scans |

The axe-core dependency is pinned via `@axe-core/playwright` 4.14.1. Tests scan
WCAG 2.0/2.1/2.2 A/AA tagged rules and report rule IDs, impact and element
selectors. The Next.js developer overlay is excluded because it is not part of
the product interface; no accessibility rules are disabled. The reflow checks
measure document and panel scroll widths rather than relying on screenshots.

Run from the repo root with Docker Desktop running and the current development
API/frontend stopped:

```sh
(cd web && pnpm install --frozen-lockfile)
bash infrastructure/e2e/run.sh
```

Chromium is already installed from Phase 7.5. If missing, run
`(cd web && pnpm exec playwright install chromium)`. Expected: 38 tests
pass, then the isolated project is removed.

## Local automated result

December 25, 2026: final code passed all 38 Chromium scenarios in 63.5 seconds
and all 38 WebKit scenarios in 86.0 seconds, including all five scenarios
covering accessibility/reflow. The saved JSON reports confirm zero failures,
skipped or flaky tests. No axe rules were disabled. WebKit testing found and
verified a fix for arrow-key scrolling; the local sign-in form also waits for
hydration before accepting input. Firefox could not launch its temporary
profile, so Firefox and manual acceptance remain open.

The expanded GitHub Actions run #10 for commit `349f084` completed successfully
on December 27, 2026. All eight jobs passed, including the hosted Chromium
browser regression job. That CI workflow does not run WebKit or Firefox. Its
frontend job reported two existing React Hook dependency warnings.

The student later ran the isolated Firefox suite with a separate macOS app-data
root: all 38 scenarios passed, including accessibility and reflow checks. The
saved JSON report confirmed zero failures, skips or flaky tests. A separate
Firefox-only temporary-directory cleanup warning did not affect the assertions;
see [the browser test report](playwright-test-report.md).

## Manual acceptance checklist

Use fictional accounts and the native demo UI. Do not upload real evidence.

On December 27, 2026, the student reported that the manual checklist below was
all good. This is a user-reported acceptance checkpoint, separate from the
automated axe and browser results; no screen-reader transcript or contrast
measurement was captured.

1. In Chrome DevTools device toolbar, try 320, 390, 768 and 1280 CSS pixels.
   Search, open the dates, change filters, view a ticket and open the new-ticket
   form. Only the ticket table should need horizontal scrolling.
2. Tab from the top of the page. The skip link should become visible; Enter
   should focus main content. Navigate through controls with Tab and Shift+Tab,
   activate buttons with Enter/Space, and scroll a focused wide table with the
   arrow keys. Confirm focus is visible, and opening and closing ticket details
   and new ticket form restores focus.
   On macOS WebKit, use Option-Tab to include links in traversal. Horizontal
   table scrolling uses a shared ArrowLeft/ArrowRight handler when the container
   itself is focused; controls inside retain their own keyboard behavior.
3. As Ari, open Manage accounts, teams, categories and Archived tickets; return
   to the queue. Check the focus movement, narrow tables and all controls.
4. Try Chrome zoom at 200% and 400% from a desktop-width window. Confirm text,
   controls and feedback remain readable; no page-wide sideways scrolling.
5. On macOS, toggle VoiceOver using Command+F5 (or the Accessibility settings).
   Listen to the headings, form labels, table headings, ticket counts and
   status messages. Check that role-specific actions are understandable without
   seeing their color. Toggle VoiceOver off when finished.

Passing axe-core is not proof of WCAG conformance. Full assistive-technology,
contrast and zoom reviews, Kendo rendering, live Microsoft
sign-in and Firefox/WebKit/mobile-device testing remain outside the initial
automated scope. Appearance preferences and the navigation drawer are a
separate roadmap milestone.

References: [Playwright accessibility testing](https://playwright.dev/docs/accessibility-testing),
[WCAG 2.2 Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow),
[WCAG 2.2 Target Size (Minimum)](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum).
