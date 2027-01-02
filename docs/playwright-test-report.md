# Application test report — December 27, 2026

## Environment and scope

Tests run against the native HTML development application: Next.js on loopback
port 13001, the real FastAPI service on 8001 and PostgreSQL 18 in the disposable
`helpdesk-lite-e2e` Docker project. All 28 migrations apply to an empty database.
The API uses the restricted `helpdesk_app` role with row-level security. Maya,
Leo, Jo, Kim and Ari are fictional test accounts. Test credentials, the database
and temporary uploaded files are removed after each run. Existing development
databases and files are not used.

The suite was expanded from eight scenarios to 38. There are no automatic
retries, so failures are investigated rather than hidden by retrying a scenario.

## Results

| Check | Result |
| --- | --- |
| Playwright Chromium | Final code: 38/38 passed in 63.5 seconds; zero failures, skips or flaky tests |
| Playwright Firefox | 38/38 passed in 74.1 seconds with isolated macOS app data; zero failures, skips or flaky tests. Post-run Firefox-only temporary-directory cleanup reported a warning |
| Playwright WebKit | 38/38 passed in 86.0 seconds; zero failures, skips or flaky tests |
| Hosted GitHub Actions | All eight jobs passed on commit `349f084`, including expanded Chromium browser regressions; WebKit and Firefox are not hosted jobs |
| Manual accessibility | Student reported the device-width, keyboard, zoom and VoiceOver checklist was all good on December 27, 2026; no separate instrumented report |
| API pytest | 346/346 passed |
| Frontend unit tests | 10/10 passed |
| TypeScript | Passed |
| ESLint | Passed; two existing React hook dependency warnings |
| Production build | Final code passed; all 19 static pages generated and routes compiled |

## Feature coverage

| Area | Verified behaviors |
| --- | --- |
| Authentication and roles | Invalid token denial and recovery; account switching; requester isolation; agent team/direct-assignment access; direct unsigned and non-admin endpoint denials |
| Ticket submission | Required and whitespace validation; creation and details; category-loading failure and retry; retained draft; lost-response retry creates only one ticket |
| Ticket lifecycle | Set priority and resolution target; claim; start work; public resolution; closed read-only views; requester reopening and resolution history; expired-window linked follow-up and original navigation |
| Conversations | Public replies across roles; private staff notes excluded from requester views and search; lost-response reply retry; 25-item reply pagination and refresh |
| Attachments | Actual upload and download; byte-for-byte file verification; inaccessible to another requester; closed-ticket download; empty, oversized, disallowed and disguised file rejection |
| Concurrent editing | Two browser sessions; stale write rejected; latest details reloaded; resolution draft retained and subsequent save succeeds |
| Assignment and audit | Admin assignment/reassignment; cross-team access granted and revoked; resolution target/status preserved; audit actor and action shown |
| Archive | Cancel confirmation; archive closed ticket; requester cannot access archived ticket; restore and retain closed status and resolution history |
| Accounts | Search; review/cancel/confirm; deactivate/reactivate; immediate API access changes; change/revert roles; audit; last-active-admin protection |
| Teams | Create, rename, deactivate; search; add/remove agent; audit; block deactivation while active categories route there |
| Categories | Create, rename, reroute, deactivate/reactivate; audit; inactive categories excluded from submissions; future tickets use new routing while existing routing remains |
| Operations | All nine count cards reconcile with resulting filtered queue; due-soon reminders do not duplicate; reminder links; scheduled overdue escalations and overdue filter |
| Queue | Live and UUID search; all status, priority, team, category, requester, assignee, unassigned and date filters; invalid date range; clearing; all eight sorts checked against API ordering |
| Navigation and recovery | Saved filters/sort restored after refresh and independent sign-in; invalid URL values ignored; stale page corrected; API outage and missing-ticket recovery |
| Excel | Real XLSX download across 28 matching tickets from page two; every title and global order verified; private notes excluded |
| Accessibility and layout | Automated axe WCAG A/AA checks; 320px/390px mobile and 768px tablet layouts; skip link and keyboard focus; contained table scrolling; requester, agent and admin views |

## Test infrastructure changes

- Added `workflows.spec.ts`, `zz-queue.spec.ts` and reusable fixture helpers.
- Extended the isolated runner to accept Playwright arguments and use temporary
  attachment storage through `serve_api.py`, keeping synthetic uploads out of
  `api/uploads`.
- Added an optional `E2E_BROWSER` selector and persistent per-engine JSON reports.
- Excluded Playwright output directories from ESLint to avoid generated-file
  scanning and races while the test runner cleans its output directory.
- Stabilized fault injection under React development-mode effect replays;
  failure responses remain active until the explicit user retry action.
- The keyboard test waits for the sign-in screen and uses Option-Tab on macOS
  WebKit to include links in traversal. A separate minimal page confirmed that
  Tab skips the link while Option-Tab focuses it; all focus assertions remain.

## Application issues found and fixed

WebKit did not scroll a focused overflow table when ArrowRight was pressed.
Added a shared keyboard handler to ticket results, account, team, membership,
category and archive table containers. ArrowLeft/ArrowRight now scroll the
focused container; keyboard events from controls inside it are left to those
controls. The browser regression checks scrolling in both directions.

A fast WebKit sign-in also left the page on the token form after submission.
The token input and submit button now remain disabled during server rendering
until React has hydrated the client. Browser input waits for that enabled state,
preventing interaction before the form's handlers are attached.

## Limits

Passing these scenarios establishes the observed local behavior, not exhaustive
correctness or production readiness. Live Microsoft Entra sign-in, MFA, session
renewal and full live role acceptance require authorized interactive test
accounts. The licensed Kendo grid, production Azure storage/scanning, deployment,
load testing and physical mobile devices are outside this run. The separate
manual accessibility checklist was reported passed, without a measured contrast
audit. Planned features such as notification preferences
and historical analytics are not implemented and cannot be accepted by this
suite. WebKit coverage concerns the engine, not the installed Safari app.

An earlier Firefox launch failed before navigating to the app, including on a
minimal static page. That earlier JSON report recorded infrastructure failures,
not application behavior. The December 27 run supersedes it: the student's
terminal output and saved JSON report confirm 38 expected, zero unexpected,
zero skipped and zero flaky results in 74.1 seconds. PostgreSQL migration head
0028 was reached, fictional data was seeded, and the Docker container, volume
and network were removed.

On December 27, the student confirmed a standalone Firefox launch using an
isolated `CFFIXED_USER_HOME`. The probe printed `Firefox launched`; its immediate
temporary-directory removal encountered `ENOTEMPTY` after the browser closed.
The disposable end-to-end runner sets the isolated app-data root on macOS for
Firefox only. The passing full run reported that macOS would not remove the
separate Firefox-only temporary directory after five cleanup attempts. The
directory contained app-data folders, not demo tokens or attachments. The
runner now preserves the test result while warning with the exact leftover path;
the database, token log and attachment directory retain strict cleanup checks.

Reproduction and isolation details: [browser testing guide](browser-testing.md).
