# Phase 7.5 | Automated browser regression testing

Playwright drives a real Chromium browser the same way a user interacts with the
site. Unlike a unit test of a query helper, an end-to-end test checks the actual
UI, Next.js proxy, FastAPI endpoints and PostgreSQL row-level security together.
The suite contains 38 scenarios using fictional demo accounts only: four original
role regressions, four baseline accessibility/reflow checks, 24 workflow checks
and six queue/export/authorization checks. The baseline accessibility scenarios
are described in [accessibility testing](accessibility.md).

| Scenario | Expected behavior |
| --- | --- |
| Maya and Leo | Each sees only their own tickets; typing search updates the grid, keyboard clearing restores it, team filters are scoped and account switching removes prior filters. |
| Maya | Public replies are visible, staff notes and admin controls are not, unsigned requests return 401, admin and internal-note requests return 403 and another requester's ticket returns 404. |
| Jo | Hardware team tickets and directly assigned cross-team work are visible; unrelated tickets are hidden; internal notes appear. |
| Ari | All four tickets are visible, awaiting-triage count filters the queue, and the account directory loads. |

## Run locally

Prerequisites: Docker Desktop running, Node 26.15.0, pnpm 11.5.2, and the
API virtual environment with `requirements-dev.lock` installed.

Stop your existing demo API and Next.js development server with Ctrl+C in
their own Terminal windows before running. The browser-test API uses port
8001 and Next.js also needs exclusive access to its development build directory.
Do not stop PostgreSQL or delete your real development databases.

From the repository root:

```sh
(cd web && pnpm install --frozen-lockfile && pnpm exec playwright install chromium)
bash infrastructure/e2e/run.sh
```

If pnpm is not on your PATH, install it with
`npm install --global pnpm@11.5.2` first. If the API environment is missing,
create it using your Python 3.14 interpreter and install the lock:
`python3.14 -m venv api/.venv`, then
`api/.venv/bin/python -m pip install -r api/requirements-dev.lock`.

Expected result: 38 passing Chromium scenarios and removal of the disposable
database, temporary credentials and temporary attachment files. The runner accepts
Playwright arguments, for example `bash infrastructure/e2e/run.sh --grep 'attachment'`.

Chromium is the default and remains the browser installed in CI. To test Firefox
and WebKit locally, install the engines once, then run each against a fresh database:

```sh
(cd web && pnpm exec playwright install firefox webkit)
E2E_BROWSER=firefox bash infrastructure/e2e/run.sh
E2E_BROWSER=webkit bash infrastructure/e2e/run.sh
```

Run these commands sequentially; each requires exclusive test ports and the
frontend development build directory. WebKit tests the engine, not the installed
Safari application or a physical iOS device.
On macOS 27, the runner gives bundled Playwright Firefox a fresh app-data root
through `CFFIXED_USER_HOME` for that test process only. A standalone launch
probe and all 38 Firefox scenarios passed with this setting on the student's
Mac. The runner retries removal after the browser exits and reports its exact
path if macOS prevents cleanup. A leftover Firefox-only app-data directory does
not change the test result; it contains no demo tokens or attachments. This
does not grant Full Disk Access or use the regular Firefox profile.
The script refuses occupied ports or existing test containers/volumes rather
than adopting them. If a previous interrupted run leaves a test volume,
inspect the named project before choosing to remove it. Never run a broad
Docker volume prune for these tests.

## Where the files live

- Test source: `web/e2e/demo.spec.ts`, `web/e2e/accessibility.spec.ts`, and
  `web/e2e/workflows.spec.ts`, `web/e2e/zz-queue.spec.ts`, and
  shared helpers in `web/e2e/helpers.ts` and `web/e2e/feature-helpers.ts`. Configuration: `web/playwright.config.ts`.
- Results: `web/test-results/` contains `.last-run.json` and failure-specific
  `error-context.md` files when available. Git ignores the results directory.
  The list reporter writes progress to Terminal. JSON reports are saved at
  `web/playwright-report/<browser>-results.json` and persist across sequential
  engine runs. HTML reports, screenshots, video and traces are not generated.
- Playwright's browser executables and FFmpeg are cached in
  `~/Library/Caches/ms-playwright/` on macOS; they are not application source.
- The PostgreSQL test volume is removed by the runner. The private temporary
  API token log is removed as well. Only fictional accounts are used.


## Isolation

- Dedicated Compose project `helpdesk-lite-e2e`, with an empty PostgreSQL
  18 volume and the database bound to loopback port 15434.
- Every migration applies as the fictional schema owner; the API uses a
  restricted runtime role, not a superuser. It seeds only fictional records.
- The isolated demo launcher uses a temporary attachment directory at port 8001; the frontend runs
  at port 13001 in development mode only with Entra and Kendo disabled.
- Generated local tokens live in a private temporary log and are discarded
  when the API exits. Screenshots, traces and video are disabled; do not
  supply or upload real credentials. Extended tests create and modify fictional tickets and accounts only in this disposable environment. Temporary attachment files are removed by the runner.
- On normal completion or caught failure, the script stops its own API and
  removes only the disposable Compose project and its volume. CI also
  cleans up the dedicated project. No existing application auth, schema,
  local attachments, Entra tenant or hosted deployment is changed.

## Hosted acceptance

The eighth job in the Quality checks workflow installs Chromium and runs the
same script on an ephemeral Ubuntu runner. Check all eight jobs after pushing.
A green Chromium browser job does not prove live Entra, Kendo,
Firefox/WebKit, all mobile or accessibility behaviors, or production readiness.

## Expanded feature coverage

Workflow checks exercise required/blank ticket validation, category-load recovery,
creation and reply retries after a lost response, public/private conversations,
reply pagination, agent priority/claim/start/resolve, reopening, expired-window
follow-ups, attachment bytes/permissions/rejections, two-session optimistic
concurrency with draft preservation, assignment and audit, archive/restore,
account search/activation/roles/audit, last-admin protection, team
creation/rename/status/membership/audit, routing constraints, category
routing/lifecycle/audit, all nine operational counts, reminders, scheduled
escalations and additional narrow admin screens.

Queue checks exercise every filter, date validation, all eight sorts, refresh and
independent sign-in, invalid URL parameters, service/missing-ticket recovery,
25-row pagination, stale-page correction, actual multi-page XLSX downloads with
content/order checks, staff-note exclusion and direct authorization denials.
Data setup sometimes uses the API; assertions check the real browser UI,
downloaded files and independently read API state. Time-dependent fixtures use
SQL only inside the dedicated disposable `helpdesk-lite-e2e` Compose project.

## Verification

December 25, 2026: four tests discovered, TypeScript and production compilation passed, ESLint passed
with the two existing hook warnings, ten frontend unit tests passed, pnpm
audit found no known vulnerabilities, and Compose/YAML/Bash configuration
checks passed. Chromium installed in an isolated test workspace. Docker socket
access and native PostgreSQL shared memory are blocked in the agent sandbox;
the agent could not execute the complete stack independently. The student ran the
full script successfully on the Apple silicon Mac: all four Chromium tests
passed in 14.4 seconds, the PostgreSQL migration head was 0028_ticket_archive,
fictional fixtures were inserted, and the container, volume and network were
removed. The student subsequently confirmed all eight hosted GitHub Actions jobs passed
on commit aacdaa7. Hosted logs were not independently inspected.


December 25, 2026 (expanded suite): the student reported 38/38 Chromium
scenarios passed in 1.1 minutes, and the saved per-engine JSON report
independently confirms 38 expected, zero unexpected, zero skipped and zero
flaky results (65.1 seconds). Migration 0028 and fictional seeding succeeded;
the disposable container, network and volume were removed. The earlier
Firefox attempt recorded a browser-launch failure; WebKit and manual
accessibility verification remain separate from Chromium acceptance.
See [the full test report](playwright-test-report.md).

Final code verification on December 25, 2026: Chromium passed 38/38 in 63.5
seconds and WebKit passed 38/38 in 86.0 seconds, both with zero failures, skips,
flaky tests or automatic retries. The final production build passed. WebKit
testing led to explicit table arrow-key scrolling and a hydration-ready token
form; both fixes are included in these final runs. Firefox remained blocked by
its temporary-profile launch error, reproduced independently of this app.

December 27, 2026: the student ran the revised Firefox runner on the Mac. All
38 scenarios passed in approximately 1.2 minutes; the saved JSON report shows
38 expected and zero unexpected, skipped or flaky tests. PostgreSQL and Docker
cleanup succeeded. macOS retained a separate Firefox-only app-data directory;
the runner reports its path without treating that residue as a failed assertion.
