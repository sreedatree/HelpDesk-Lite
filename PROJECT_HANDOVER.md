# HelpDesk Lite project handover

**Current checkpoint: January 2, 2027** · [Repository](https://github.com/sreedatree/HelpDesk-Lite)

**Git checkpoint:** [PR #27](https://github.com/sreedatree/HelpDesk-Lite/pull/27) merged into `develop` at `790b792`. Local `develop` is synchronized with `origin/develop`; the new `feature/analytics-reporting` branch starts from this verified baseline. `main` remains at `a30d472`. Existing untracked Postman directories remain excluded.

**Database migration head:** `0029_workspace_preferences` verified in disposable hosted CI with owner isolation checks. The persistent local demo was last verified at 0028; live Entra acceptance remains separate.

## Current stopping point

- Local ticket lifecycle, filters/search/export, conversations, local attachments, admin assignment/accounts/teams/categories, archive/restore and operational counts are implemented and previously accepted within their recorded scopes.
- First live Microsoft requester sign-in and administrator bootstrap were accepted; full live role, denial and session-renewal checks remain outstanding.
- Last recorded quality baseline: 357 API tests, 11 frontend unit tests, TypeScript, production build and staging smoke. The earlier 38-case browser suite passed in Chromium, WebKit and Firefox. Hosted CI run #23 on `cef2054` passed all eight jobs. These are historical results, not reruns for this checkpoint.
- Azure staging is paused. West US 3 B1ms failed with `SkuNotAvailable`; North Central US returned `RegionalAllocationFailed`; West US 2 reported an offer restriction. A SKU appearing in the region listing did not guarantee actual provisioning.
- The student inventoried and removed the eight listed staging networking resources by deleting `rg-helpdesk-lite-staging` and confirmed the group no longer exists. No operational PostgreSQL server appeared in the inventory. Entra app registrations are intentionally retained. A wider billing/resource review remains open.
- Preserve the staging security configuration, local demo, isolated Entra environment, GitHub workflow and historical evidence. No replacement hosting platform has been chosen.

## Workspace redesign implementation checkpoint

- Added a shared route-group layout under `web/app/(workspace)`. The pre-existing production/staging/identity configuration checks now guard the entire workspace rather than only its root. The authentication popup bridge and API proxy remain outside this layout.
- `workspace-session.tsx` owns memory-only tokens, Microsoft sign-in and renewal, verified `/me` profile, account switching and queue-return state. `workspace-shell.tsx` owns sign-in UI, accessible main landmark, sidebar and role-specific navigation. Account switching drops the current session and navigates to the root without carrying the active queue parameters.
- `/` remains a backwards-compatible queue; `/tickets` is a separate queue route, `/tickets/[id]` renders the existing ticket details as its own page, `/dashboard` provides an overview, `/settings` displays account information, and `/admin/[section]` hosts the existing accounts, teams, categories and archive tools. The admin route checks the verified role; FastAPI and PostgreSQL still enforce authoritative permissions.
- Ticket navigation remembers the applied queue URL, attempts to return keyboard focus to the originating row and supports related tickets/follow-ups. Access tokens never enter URL or browser storage. Full reloads intentionally still require sign-in. Existing count cards remain on the queue for compatibility while the dashboard is being established.
- Sidebar has a preliminary violet accent and responsive collapse behavior; persistent themes, density, saved sidebar preferences and activity timeline remain pending. No dependency, API contract or database schema changes.
- Validation for this checkpoint: 357 API pytest tests, 11 frontend Node tests, TypeScript, ESLint with no warnings and production build passed. The obsolete ticket-client lint suppression was removed. Playwright discovers 41 tests, including three new navigation tests; the existing production smoke script was extended to test the runtime guard on all workspace routes. Both runtime smoke and disposable browser runs were blocked by loopback bind permissions (EPERM) before executing their assertions. Docker socket access also failed. These initial limitations were followed by student-run Chromium testing below; do not claim live Entra or staging runtime acceptance yet.
- January 2 browser attempt: the student successfully started and cleaned up the isolated database, but macOS Bash 3.2 stopped the runner before Playwright started. The empty-array compatibility issue in `infrastructure/e2e/run.sh` is fixed and syntax/environment argument checks passed locally. Rerun the full suite to verify.
- January 2 Chromium rerun: saved JSON confirms 39 passed, two failed, no skipped or flaky tests (74.6 seconds). All 38 historical scenarios and the filtered queue return/keyboard route test passed. Both remaining scenarios displayed the expected denial messages but Playwright also matched the Next.js route-announcer alert. Scoped both assertions to the main landmark without changing access controls or the announcer. Full acceptance still requires a rerun.
- January 2 second Chromium rerun: saved JSON confirms 40 passed, one failed, zero skips/flakes (86.3 seconds). All three navigation scenarios passed. A historical expired-follow-up scenario timed out before opening its initial ticket; the snapshot still showed the filtered queue. A likely race between debounced search and Next.js navigation is addressed by guarding queue URL writes and search updates while opening a ticket. Added a slow-route regression (42 total); full acceptance remains pending.
- January 2 final Chromium run: saved JSON confirms 42/42 passed, zero failures, skips, flaky results or retries (63.8 seconds). All historical workflow tests and four new navigation scenarios passed, including expired follow-up and slow navigation. The student reported successful disposable database/container/network cleanup. The production build also passed after the final navigation changes. The Chromium checkpoint is accepted; manual redesign review, updated WebKit/Firefox, extended staging runtime smoke and live Entra remain open.
- Added an optional local `bash infrastructure/e2e/run.sh --preview` mode for manual review of the real application with disposable fictional data. It prints local demo tokens, runs Next.js on port 13001, and uses the existing isolated API/migration/cleanup pathway. Bash syntax and argument rejection checked; the student opened the preview and later approved the combined redesign. The agent cannot independently access Docker.
- The student opened the preview and approved the initial layout; full manual per-role/keyboard/mobile review is not implied.
- Activity timeline increment: `activity-timeline.tsx` provides shared ticket event presentation. `ticket-audit.tsx` summarizes known status, priority and assignee-name changes, preserves newest-first API ordering and pagination, exposes raw changed fields only in a collapsed administrator-only disclosure and adds a retry. `ticket-details.tsx` reuses the layout for public resolution history and legacy cycle entries without any new data sources. No change to API, RLS, schema, or staff-note visibility. TypeScript and ESLint passed; the new workflow scenario (43 total) covers retry, empty state, summaries, keyboard disclosure, paging and role denials; runtime verification is pending.
- Appearance increment: `workspace_preferences` stores per-account theme, density and sidebar state. Migration 0029 forces owner-only RLS; the API accepts only known non-null preference fields, never a client account ID. The shared frontend preference provider is keyed by verified account ID, aborts stale requests, applies settings optimistically and reports failures without claiming they saved. Settings offers system/light/dark, compact/comfortable and reset; sidebar toggles are persisted. Shared semantic CSS variables support explicit/system dark themes and compact spacing, including the timeline and optional Kendo palette tokens (Kendo rendering not verified).
- New verification: 369 API tests including 12 new preference checks passed, 11 frontend unit tests passed, TypeScript, ESLint and production build passed; migration SQL rendered offline. Playwright discovers 45 cases including timeline, theme persistence, mobile dark-mode axe checks, and real PostgreSQL owner-scope read/update/insert checks. Docker/loopback sandbox limits still prevent agent execution of the full stack.
- The student reopened the combined preview and reported that the overall design looks good for now. Treat this as a visual checkpoint, not full per-role, keyboard or accessibility acceptance. Next: stop the preview and run the expanded 45-case Chromium suite (it applies 0029 in a disposable database), then address any failures before broader acceptance. Updated Firefox/WebKit, staging runtime smoke, manual role/keyboard and live Entra checks remain separate.

### Hosted CI follow-up (January 2, 2027)

- PR #27 now targets `develop`; initial hosted Chromium run passed 40/45, with four accessibility failures and one simulated audit-outage failure. Fresh migrations/RLS and all other quality jobs except the frontend dependency audit passed; both publish jobs succeeded. The expanded preference tests passed on that hosted run.
- Corrected the theme toggle accessible name to contain its unchanged visible text, and updated its browser locator. Kept the timeline outage mock active until the error is observed and the retry is requested, rather than consuming the mock on a potentially aborted initial fetch.
- The audit reported six advisories (five moderate, one low) in `glob`, `minimatch`, and `@isaacs/nonrecursive-glob-match`. Scoped overrides resolve `glob` 14 to 15.0.14, `minimatch` 11 to 11.0.25 and the helper 1 to 1.1.11. No audit exclusions or severity downgrades. Regenerated the lockfile; local `pnpm audit` reports no known vulnerabilities and frozen lockfile-only install passed. Glob crosses a major version; optional licensed Kendo compatibility remains to be verified.
- Rerun the full hosted checks after pushing the fixes; keep PR open until green. TypeScript, ESLint and Playwright discovery (45 cases) passed with the existing local installation. The patched lockfile is verified by the audit but the existing local node_modules still contains the older resolved packages; a clean CI installation and runtime check remain necessary. Docker socket access was denied to the agent. Full local Docker/browser rerun, live Entra and other browser checks remain pending.

### Hosted acceptance and merge (January 2, 2027)

- Verified the [push quality run](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/53341508894) and [pull-request quality run](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/53341516839) on `d583f69`: all eight jobs succeeded in each workflow, including Chromium (expanded 45-scenario suite), clean dependency installation and audit, migration/RLS and container/storage smoke checks. Both jobs in the [publish workflow](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/53341508905) also succeeded.
- PR #27 is merged into development at `790b792`. This closes the redesign's hosted acceptance checkpoint, not its outstanding manual, optional Kendo, updated cross-browser or live Entra acceptance. No production deployment or promotion to main was performed.
- Next feature branch: `feature/analytics-reporting`. Plan the role-scoped metrics, date ranges, permissions, UI and acceptance criteria before implementation.

## Redesign checkpoint and remaining verification

Design decisions: modern minimal, single violet brand accent, collapsible navigation, dedicated ticket pages in the same browser tab, readable timeline with expandable authorized details, and persisted user preferences.

1. Completed: inspect `web/app/AGENTS.md`, existing session functions, page runtime guards, query persistence, ticket and admin components, styles and browser tests.
2. Implemented, Chromium accepted (live Entra/staging smoke pending): move the session lifecycle into a shared layer that survives in-app navigation; preserve Microsoft token renewal/expiry, local test tokens, account switching and fail-closed runtime configuration. Do not put access tokens in URLs or preference storage.
3. Implemented, Chromium accepted (manual and cross-browser review pending): introduce a shared shell and dedicated routes for Dashboard, Tickets, ticket details, admin management and Settings. Keep role-specific entry points and backend authorization; an inaccessible ticket must remain inaccessible by direct URL. Return to the previous filtered queue and restore sensible keyboard focus. Reuse existing details/actions and related-ticket/follow-up behavior.
4. Implemented, hosted Chromium accepted: improve the activity timeline using existing authorized event sources. Keep raw audit admin-only and internal notes staff-only. Preserve chronological order, labels and timestamps; handle loading, empty states and pagination.
5. Implemented, hosted Chromium and disposable database acceptance verified: appearance and workspace preferences (system/light/dark, density, sidebar collapse), current-user API, owner-only storage, responsive navigation and keyboard focus. Test cross-account isolation, refresh, sign-in, defaults and theme contrast.
6. Run frontend type/lint/unit/build checks and browser regressions, plus API/database isolation checks for any new preference storage. Verify mobile reflow, contrast, reduced motion, direct links, browser Back, filter persistence and existing role workflows. Record actual results separately from planned tests.
7. Update the primary README, this handover and the learning log at every substantive milestone. Update API/database references and related docs when their contracts change. Keep secrets, local Postman folders and unrelated changes out of commits.

After the redesign: role-scoped analytics, notification center and delivery preferences, additional admin UX, saved dashboard layouts, broader search and eventual hosting. Cloud deployment is not a prerequisite for the redesign.

## Prior checkpoint (December 23, 2026; historical)

The following notes are kept for context, not as the current plan.

**Current checkpoint: December 23, 2026** · [Repository](https://github.com/sreedatree/HelpDesk-Lite)

**Git checkpoint:** [`412bd07`](https://github.com/sreedatree/HelpDesk-Lite/commit/412bd07051eb6aaf753118a87ea062c7d0c5ee95), main/develop synchronized at accepted Phase 6.3, PRs [#20](https://github.com/sreedatree/HelpDesk-Lite/pull/20) and [#21](https://github.com/sreedatree/HelpDesk-Lite/pull/21) merged. Team feature branch deleted. Local branch `feature/admin-category-management` contains uncommitted Phase 6.4 implementation awaiting acceptance.

**Database migration head:** `0025_admin_category_management` (0024 accepted; 0025 requires local verification).

## Current stopping point

- Phases 1–5 locally accepted: core ticket lifecycle, SLA, scoped search/filter/export, public replies, internal notes and private local attachments.
- Phase 6.1–6.3 locally accepted: admin assignment, account access management, team configuration, membership and audit. Student confirmed migration 0024 and rollback lab/browser verification.
- Phase 6.4 implemented: category directory, versioned name/status/routing, active destination guard and audit. Existing tickets preserve routing and assignments. 16 application tables plus Alembic tracker.
- Automated baseline: 290 API tests, six frontend URL tests, TypeScript and offline SQL generation. Local live acceptance pending for 0025.
- Next: test 0025, rollback lab and browser acceptance, close out Git and docs. Then Entra ID, archive/restore and operational counts; production storage/scanning/CI/deployment remain planned.
- Keep credentials and Postman workspaces outside Git. Use fictional accounts and evidence. See README, API and database references, requirements and learning log before resuming.

## Historical handover (December 21, 2026)

The sections below capture the earlier checkpoint at migration 0016 and may describe already-completed tasks as planned. The current checkpoint above and maintained repository references take precedence.

## 1. Project overview and goals

HelpDesk Lite is a campus IT ticketing app for learning full-stack development through a complete release cycle. A requester reports a problem and tracks it. A support agent claims and works on tickets within their scope. An administrator reviews escalations and audit history. The first release is a responsive, single-school web app using fictional accounts and sample data during development. A possible mobile client comes after the web release and can reuse the versioned API.

The learning goal is to follow a feature from requirements and permissions to a database migration or query, API contract, browser interaction, automated tests, Git review, and deployment. The release demo should show Maya submit a printer ticket, Jo claim and resolve it, Leo see zero results for Maya's ticket in search and Excel, and Ari review the audit trail. Once comments and uploads exist, add a staff-only note and authorized evidence download to the demo.

### Architecture

```mermaid
flowchart LR
    Web["Next.js and React web app"] --> Proxy["Next.js route handler"]
    Proxy --> API["FastAPI /api/v1"]
    API --> DB["PostgreSQL with RLS"]
    Worker["Python deadline worker"] --> DB
```

Today, the web app uses the development-only `/api/local/*` Next.js proxy to call FastAPI over loopback. Swagger and Postman can call FastAPI directly. FastAPI owns validation, application permissions, and database transactions. PostgreSQL enforces row-level security (RLS) even when the request comes through a different client. The deadline worker is a separate process that calls database functions for reminders and escalations.

The production target adds Microsoft Entra ID sign-in and API token verification, private Azure Blob evidence storage, and Application Insights telemetry. The current production web build shows a sign-in-required placeholder. Local demo tokens are available only through the local launcher. Cloud hosting and mobile are future milestones.

## 2. Tech stack

Versions below come from the repository manifests or the observed local environment. The target stack comes from the original brief and [design](docs/design.md).

| Area | Implemented or observed today | Planned or requested |
|---|---|---|
| Web framework | Next.js **16.4.5** App Router, React and React DOM **19.2.4**, TypeScript **5.9.3**, React type packages **19.3** and Node types **20** by manifest range. pnpm is pinned to **11.5.2**. Local Node observed at **26.15.0**. Turbopack is the normal dev path. | Agree on a supported Node version for CI and deployment. |
| UI and styling | React components in `web/app/`, plain CSS, an HTML table by default, and an optional KendoReact Grid **15.1.0**. Meridian **14.5.0**, Kendo data-query **1.7.4**, SVG icons **5.5.0**, licensing **1.13.1**. | Additional KendoReact buttons, date inputs, dialogs, dropdowns, indicators, inputs, intl, and layout components. Shared `components/ui/` wrappers, Tailwind **4.3.3** through `@tailwindcss/postcss`, and Lucide React **1.48.0**. |
| API | Python **3.14**, observed at **3.14.7**. FastAPI **0.168.1**, Pydantic **2.14.4**, Uvicorn **0.58.0**, SQLAlchemy **2.1.10**, and psycopg **3.3.10** with its binary package. Exact dependencies are in `api/requirements-dev.lock`. | Production Entra access-token validation and server-side user mapping. |
| Data and export | PostgreSQL **18**, local executable observed at **18.6**. Alembic **1.20.1**. XlsxWriter **3.3.7** generates real XLSX files. | Private Azure Blob Storage evidence. The brief lists `@azure/storage-blob` **12.34.0**. Decide which storage operations belong in the Python API and which belong in the browser before selecting the Python SDK and upload flow. |
| Identity and telemetry | Loopback-only development tokens for seeded accounts. Health and database readiness endpoints. | `@azure/msal-browser` **5.23.0**, `@azure/msal-react` **5.7.1**, Application Insights Web **3.4.4** and Node **3.16.0**, and a Python OpenTelemetry integration. |
| Testing and delivery | pytest **9.2.0**, HTTPX **0.29.0**, Swagger and Postman, SQL RLS lab, TypeScript checks, and Next.js builds. | Vitest **4.1.12**, jsdom **30**, Testing Library React **16.3**, jest-dom **7**, V8 coverage, Playwright **1.63.0** in Chromium, and local report viewing. ESLint **9.39.5** with Next config, Ruff, dependency audits, GitHub Actions, Docker Compose and Azurite, staging, and a release rehearsal. |

Kendo license activation runs in `dev:kendo` and `build:kendo`. Keep the license, database passwords, bearer tokens and local Postman workspace files out of commits.

## 3. Coding standards and architectural rules

### Where to work

| Path | Responsibility |
|---|---|
| [`web/app/`](web/app/) | React screens, forms, labels, CSS and Next.js App Router files. Queue work starts in `tickets-client.tsx`. |
| [`web/app/api/local/`](web/app/api/local/) | Development route handlers and `proxy.ts`. Forward allowlisted query parameters and the bearer token. The workbook route forwards the binary response. |
| [`api/app/`](api/app/) | FastAPI routers, Pydantic models, SQLAlchemy transactions, account mapping and worker. Start in `tickets.py` for the ticket list and export. |
| [`api/migrations/versions/`](api/migrations/versions/) | Ordered Alembic schema, data backfills, policies and functions. Add a new numbered revision for a schema change, with upgrade and downgrade behavior. |
| [`api/seeds/`](api/seeds/) · [`api/tests/`](api/tests/) · [`tests/rls/`](tests/rls/) | Fictional development fixtures, Python tests, and the database isolation lab. |
| [`docs/`](docs/) · [`LEARNING_LOG.md`](LEARNING_LOG.md) | Requirements, architecture, permission matrix, wireframes, API sketches and the student's verified progress. |
| `infrastructure/` · `.github/workflows/` | Reserved for infrastructure and automation. Both are placeholders at this checkpoint. |

Read [`web/AGENTS.md`](web/AGENTS.md) before web changes. It directs contributors to the installed Next.js guides because this version has breaking changes. Use the existing file conventions. API and database fields use `snake_case`, React components use PascalCase, and the existing component files use kebab-case. Keep the versioned FastAPI contract independent of the web UI.

### Rules to preserve

- **Separate identity, membership, and ownership.** `users` holds all user accounts, including requesters, agents and admins. `team_members` is the many-to-many join between users and support teams. A ticket stores its original requester, routing team and optional assignee. Direct assignment and team membership are separate paths to agent visibility.
- **Keep database roles separate.** Apply migrations as `helpdesk_owner`. Run ordinary app requests as restricted `helpdesk_app`. FastAPI derives the account and role from verified authentication, then sets transaction-local `app.user_id` and `app.role` with bound parameters. Protected tables use RLS. The normal queue excludes archived rows. Requesters see their own tickets, agents see their team's or directly assigned tickets, and Ari sees all tickets eligible for the normal queue.
- **Derive ownership and routing on the server.** Ticket IDs are generated on the backend. The authenticated requester and active category determine ownership and routing. A client-generated `request_id` is a retry key, with uniqueness scoped to the requester. The original submission is saved in JSONB. Repeating the equivalent submission returns the existing ticket, and reusing the key with changed fields returns a conflict.
- **Check role, scope, state and version for writes.** Use conditional updates and audit changes in the same transaction. Follow the existing meanings of `401` for missing or invalid authentication, `403` for a forbidden action, `404` for a hidden or missing ticket, `409` for stale or conflicting state, and `422` for invalid input. A filtered list with zero matches returns `200`.
- **Keep public history and internal audit separate.** Public resolution notes and resolved/reopened events follow the parent ticket's visibility. Admin-only audit records carry the action, actor, timestamp and recorded field changes in JSONB. The admin endpoint and PostgreSQL both check audit access. Preserve earlier resolution cycles after reopening.
- **Keep list, count and export consistent.** Reuse `ticket_list_filters()` and the shared ordering. Bind search text and filter values, and use an allowlist for any new sort keys. Counts and page rows use the same read-only repeatable-read transaction per request. Excel uses the same ticket visibility, filters and order, with all pages represented. Write exported strings explicitly as text and keep raw audit data out of the workbook.
- **Document and test each feature in the same handoff.** Put manual steps and expected results immediately under each feature summary. Include accounts and example values. Explain the UI → Next.js → FastAPI → SQL path where it helps the student. Record the user's actual observations and automated verification separately.

The documented Git convention is feature branches through `develop`, with reviewed releases going to `main`. The recent features were built on a chain of feature branches. Continue from the checkpoint above or branch from that commit to keep the implemented work in scope. The branch and its upstream were in sync at handover. The untracked `.postman/` and `postman/` folders were intentionally kept local.

## 4. Current progress and evidence

| Area | Current state and evidence |
|---|---|
| Local environment and roles | Next.js and FastAPI are wired to PostgreSQL. Seeded users are Maya and Leo (requesters), Jo (Hardware agent), and Ari (admin). Kim appears in the design and SQL examples. Role separation was exercised in the browser, Swagger, Postman and isolated PostgreSQL checks. |
| Core workflow | Requester submission, active-category routing, safe retries, ticket list and details, agent claim and start work, and closure with a public resolution. Staff priority triage uses Low, Normal or High, with resolution targets of 72, 24 or 4 hours. Version checks protect edits and claims. |
| Reopening and follow-ups | The requester can reopen their own closed ticket before 168 hours. At or after that boundary, an eligible closed ticket can produce a new linked follow-up. Prior resolution notes survive reopening. The user tested both flows. |
| Deadlines | Overdue badge and filter, manual agent reminder check, automated worker, and admin escalation queue. Reminders begin at 75% of the resolution window for eligible assigned tickets. Escalations are recorded when eligible tickets become overdue, including unassigned tickets. Ticket ID plus cycle number prevents duplicate entries. |
| Resolution and audit history | Migration `0015` adds `ticket_history_events` for public resolved/reopened actions. Migration `0016` adds the `audit_log.actor_name` snapshot and admin-only audit read policy. The user confirmed the public history Postman check and the local audit check. Isolated PostgreSQL checks covered backfills and access. |
| Search | `GET /api/v1/tickets` supports `q`, `status`, `overdue_only`, `page` and `page_size`. Search is literal case-insensitive substring matching on title or description, or exact matching for a complete UUID. Default page size is 25. Order is `updated_at DESC, id DESC`. The user confirmed browser testing with Maya and Leo. |
| Excel export | `GET /api/v1/tickets/export.xlsx` returns `helpdesk-tickets.xlsx`. It uses the same applied search, filters, visibility and order as the queue. An empty result exports headings. The limit is 50,000 rows. Automated checks covered workbook output and literal formula-like titles. An isolated PostgreSQL test matched Ari's 32 authorized results to both pages, in order. The user confirmed the live download worked. |

**Quality checkpoint:** On December 21, all 52 API tests and the TypeScript check passed, and Alembic reported a single head at `0016_admin_ticket_audit`. The Next.js build passed in the previous session. The maintained [SQL isolation lab](docs/rls.md) and [API test instructions](api/README.md) describe reproducible checks. This is a local development milestone. Browser test automation, production sign-in and deployment remain on the roadmap.

| Commit | Work |
|---|---|
| `bddb428` | Public resolution and reopening history with actor names |
| `347e558` | Admin-only per-ticket audit history |
| `f4e0ba7` | Scoped ticket search and Excel export |
| `74d2763` | Learning log and reproducible audit, search and export test instructions |

For a schema walkthrough, start with [`0001_ticket_schema.py`](api/migrations/versions/0001_ticket_schema.py), [`0002_ticket_read_rls.py`](api/migrations/versions/0002_ticket_read_rls.py), and then migrations `0006` through `0016` as the workflows add tables, policies and triggers. The base tables are `users`, `teams`, `team_members`, `categories`, and `tickets`. The implemented workflow adds `audit_log`, `resolutions`, `deadline_reminders`, `deadline_escalations`, and `ticket_history_events`. Alembic tracks the applied revision in `alembic_version`. The database design includes additional proposed tables. Read the migrations to confirm which columns exist today.

## 5. Start and verify locally

Run the commands in separate Terminal tabs. Use the current Git checkout. For a fresh database, follow [API setup](api/README.md) to create the database and roles, apply migrations with the owner credentials, and load `api/seeds/local.sql`.

**API setup and verification, from `api/`**

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pytest -q
.venv/bin/python -m alembic heads
```

Reuse `.venv` if it already exists. To apply pending migrations, make the owner password available privately via libpq and run the following command.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
```

**Local FastAPI with demo sign-in, from `api/`**

```sh
DEV_AUTH=1 DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m app.dev --prompt-password
```

Enter the application role password at the private prompt. Use fresh tokens from this process in the web app, Swagger, or Postman. FastAPI is on [port 8001](http://127.0.0.1:8001/docs). [`/health`](http://127.0.0.1:8001/health) checks the process, and [`/ready`](http://127.0.0.1:8001/ready) checks database connectivity. Swagger or `/openapi.json` is the quickest way to check whether the running process has a newly added route. A port-in-use error usually means another process is listening. Inspect it with `lsof -nP -iTCP:8001 -sTCP:LISTEN`, then restart the known FastAPI process in its own Terminal tab.

**Web, from `web/`**

```sh
pnpm install --frozen-lockfile
pnpm dev
```

Open [HelpDesk Lite](http://127.0.0.1:3000/) and paste one of the fresh local tokens. If pnpm is missing, [the web README](web/README.md) shows the pinned `npx` invocation. If the Turbopack file watcher fails, use this fallback.

```sh
WATCHPACK_POLLING=true pnpm exec next dev --webpack --hostname 127.0.0.1
```

For the licensed grid, run `pnpm dev:kendo`. For verification, run `pnpm typecheck` and `pnpm build`. For automatic deadline testing, start the worker separately from `api/`.

```sh
DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m app.reminder_worker --prompt-password
```

The worker checks immediately and then every 60 seconds. Add `--once` for one pass. See the API README for fixtures and expected results.

## 6. Immediate next step and roadmap

### Next session | Add priority filtering to the queue and Excel

The last agreed checkpoint is additional filters. Start with priority as the smallest shareable change, then add team, date range and sort. Confirm the exact date field and team selector behavior while refining their contracts.

1. **Establish the baseline.** Confirm the branch and migrations, run the API suite, and check the existing list and XLSX export. Use Maya, Leo and Ari to establish expected visibility.
2. **Define the priority contract.** Add an optional filter for Low, Normal, High and **Awaiting triage**. An omitted filter includes all priorities. The awaiting-triage option maps to SQL `priority IS NULL`.
3. **Apply it in both endpoints.** Add the filter to FastAPI validation and the shared `ticket_list_filters()` helper. Use bound values and keep counts, pages and workbook rows under the same existing RLS policies.
4. **Expose it in the web queue.** Add the control to the existing toolbar. Update the browser's shared query builder and both proxy allowlists. Reset to page one on filter changes. Confirm the workbook uses the applied filter even when the user exports from a later page.
5. **Verify before extending.** As Ari, apply **Awaiting triage**, then combine it with a search term and export. Compare IDs and order across queue pages and the workbook. Repeat as Maya to confirm she only sees her own matches. Test a triaged ticket, a zero-match filter, and an invalid query value. Run the API tests and web build, and record the live result after the user tests it.
6. **Add the remaining filters in small slices.** Validate team IDs and define role-appropriate selector options. Agree on the date column, such as `updated_at`, and use UTC with an exclusive upper bound. Add allowlisted sorting with `id` as a stable tie-breaker. Follow the design goal of retaining applied filters and sort in the URL on refresh. Keep credentials out of the URL.

### Remaining web release milestones

| Order | Work | Completion evidence |
|---|---|---|
| 1 | Finish queue filters, sort and Excel parity. | Browser queue, API pages and workbook match for the same authorized search. |
| 2 | Add public comments, staff-only notes and evidence attachments with private Blob storage. | An authorized requester can read a public reply and download eligible evidence. Internal notes and another requester's files stay outside their scope. |
| 3 | Integrate Microsoft Entra sign-in and finish admin operations. Build user and team management, category management, assign/reassign and archive/restore. | Active account and team changes take effect on subsequent requests. Role checks and audit events hold through the API and database. The deployed app uses production sign-in. |
| 4 | Add repeatable quality and CI checks. Include Chromium workflows, responsive and keyboard checks, fresh migrations, pooled-connection isolation, types, lint and dependency checks. | A clean checkout passes automation and the main workflow works at a narrow viewport. |
| 5 | Deploy and rehearse the first web release. Provision staging, telemetry, backups and recovery. Document smoke tests and rollback. | Deploy from a clean checkout, demo all three roles and restore a test backup to a separate database. |

Broader analytics, saved layouts, notification preferences and the separate mobile client are later milestones. The mobile client should reuse the API once web authentication, permissions and attachment access are proven.

### Source of truth

Use [the learning log](LEARNING_LOG.md) for verified milestones, manifests for versions, route code for live API contracts, and migrations for actual schema and RLS. [The original README](README.md), [design](docs/design.md), [backlog](docs/backlog.md), and [permission matrix](docs/permissions.md) describe the plan and include proposals that still need implementation.
