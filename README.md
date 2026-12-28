# HelpDesk Lite

A full-stack campus IT help desk built as a solo learning project, from requirements and database design through a working web application, testing and eventual deployment.

Students report issues and track their resolution. Support agents manage their assigned work and team queues. Administrators monitor escalations, review audit history manage registered account access and, in later milestones, manage routing.

**Current stage (December 27, 2026):** Phases 1–5 are complete for the planned local-development scope. The ticket lifecycle, all 11 queue search/filter/sort/URL-persistence capabilities, public replies, staff-only notes and authorized ticket attachments have passed local acceptance. Migration 0021 and the rollback-only attachment security lab were confirmed by the student. Production Azure Blob storage, quarantine and malware scanning remain required before accepting real files. Phase 6 (production identity and administration) is underway; admin assignment/reassignment is student-tested locally, and account management is also student-tested locally. Phase 6.3 team and membership management has passed student-reported local acceptance. Phase 6.4 category management has passed student-reported local acceptance and is merged. Phase 6.5 reached its first live development milestone: the student confirmed isolated database migration and readiness, Microsoft sign-in, ticket creation, and sign-out/sign-in all passed. Migration 0027, its rollback lab, the initial administrator promotion and the account audit view passed student-reported live acceptance. MFA enrollment for additional test members is deferred, without changing tenant security defaults. Negative access tests, the separate demo rollback lab, session renewal verification and full live role acceptance remain pending. Phase 6.6 archive/restore has passed student-reported demo migration, rollback lab and browser acceptance on a stacked feature branch. Phase 6.7 operational counts passed student-reported demo acceptance. Phase 6 is locally accepted for the implemented administration scope, with broader live Entra acceptance still outstanding. Phase 7.1 continuous integration passed student-reported hosted acceptance: all three GitHub Actions jobs succeeded after correcting the workflow service context. Phase 7.2 linting and dependency security checks passed student-reported hosted validation; tracked React lint debt remains. Phase 7.3 container packaging and Docker Compose smoke checks passed the student-reported Apple silicon Mac rehearsal and all six hosted CI jobs. Phase 7.4 Azurite private-storage rehearsal passed native emulator checks and student-reported Docker and hosted acceptance. Phase 7.5's four automated Chromium browser regression scenarios passed on the student's Apple silicon Mac, and the student confirmed all eight hosted CI jobs passed on commit aacdaa7. Phase 7.6 adds responsive layouts, keyboard improvements, four accessibility/reflow checks and expanded fictional workflow and queue regression coverage (38 browser scenarios total). The 38-scenario suite passed locally in Chromium, WebKit and Firefox, with zero failures, skips or flaky tests in each saved report. Expanded GitHub Actions run #10 passed all eight jobs on commit 349f084, including hosted Chromium browser regressions. The Firefox run used an isolated macOS app-data directory; its leftover app-data cleanup warning is tracked separately from the passing browser tests. The student reported the manual accessibility checklist passed, while full live Entra verification remains pending. HelpDesk Lite is not yet a production release.

## Project goals

- Deliver a responsive, single-school web application with requester, agent and administrator roles.
- Enforce authorization in the API and PostgreSQL, not just in the browser.
- Take a feature from user story to schema/query, API contract, UI, tests, Git review and deployment.
- Keep the versioned API independent of the web client for a possible future mobile app.
- Use fictional accounts and synthetic data during development.

## Current capabilities

| Area | Progress |
|---|---|
| Database and backend | PostgreSQL schema, restricted application role, row-level security, Alembic migrations and FastAPI endpoints. |
| Requester workflow | Submit tickets, view authorized tickets, read public resolutions, reopen within seven days, create linked follow-ups after that window. |
| Agent workflow | Team and assigned queues, claim, start work, triage priority and resolve/close. |
| Deadlines | Low/Normal/High resolution targets, overdue filter and badges, manual and scheduled reminders, escalation queue. |
| Admin workflow | Authorized queue, overdue escalation review and admin-only per-ticket audit. Admin assignment/reassignment and active-agent chooser verified locally; account directory, role and activation management, and account audit verified locally; team directory, creation, rename/status and audited membership management verified locally; category directory, creation, rename/status, routing and audit verified locally. |
| Search and export | Scoped case-insensitive title/description search or exact UUID, paginated results, Excel export across all matching pages. Live typing and priority/status/overdue chips passed manual acceptance. Team, category, requester/assignee (including Unassigned), and updated-date chips tested. Sorting operates across all matching pages and Excel. Applied search, filters, sort and page survive a refresh or copied URL after sign-in. |
| Collaboration | Public ticket replies with scoped read/write access, server-generated author labels, retry-safe posting, and read-only closed-ticket conversations. Staff-only notes verified with independent database and API access controls. Local private attachment upload/download verified with role scope, format/size screening and closed-ticket restrictions. Azure integration and scanning remain pending. |
| Authentication | Local demo tokens and database account mapping. Opt-in Entra API access-token verification, requester provisioning and MSAL sign-in implemented. First live sign-in, ticket creation and returning-account flow passed student testing. |
| Verification | 346 API pytest tests, ten frontend unit tests, isolated PostgreSQL RLS labs, TypeScript/build checks, recorded Swagger/Postman/browser tests, and 38 locally verified end-to-end tests each on Chromium and WebKit. All eight CI jobs passed on expanded Phase 7.6 commit 349f084, verified in GitHub Actions run #10. |

## User stories and acceptance progress

This is the original 18-story backlog with implementation status. **Complete** means the core story has been implemented and previously exercised; **In progress** means only some acceptance criteria are met, or live acceptance is pending. See the [full acceptance criteria](docs/backlog.md) and [learning log](LEARNING_LOG.md) for evidence.

| # | As a user, I want to... | Status | Evidence or remaining work |
|---|---|---|---|
| 1 | Sign in with my school account | In progress | Local tokens and account changes implemented; local deactivation and role changes accepted; Entra verification, provisioning and sign-in implemented with synthetic tests and student-confirmed live requester sign-in, ticket creation and returning-account tests. Denial/renewal tests and production identity remain pending. |
| 2 | Report an issue | Complete | Validated submission, server routing/ownership, idempotent retry. |
| 3 | See my authorized queue | Complete | Scoped list/details tested for seeded roles; hidden ticket returns 404. |
| 4 | Claim and resolve work as an agent | Complete | Claim, start, priority and public resolution tested. |
| 5 | Narrow a long list | Complete | All search chips, server-side sorting, page navigation, clear/reset and URL persistence locally tested. |
| 6 | Search from every screen | In progress | Queue search, exact ID, live typing and private-note exclusion tested; wider navigation remains. |
| 7 | Export my results | Complete | Filtered and sorted XLSX parity, literal text, role scope and internal-note exclusion tested. |
| 8 | Discuss a ticket | Complete | Public replies and staff-only notes implemented and tested through API, direct database and browser workflows. Notes generate no notifications. |
| 9 | Attach evidence | Complete for local development | Local private storage, size/type screening, scoped downloads and direct SQL/browser acceptance confirmed. Production Blob storage and scanning remain. |
| 10 | Avoid overwriting another edit | In progress | Versioned writes and conflict handling implemented; review draft preservation and two-browser workflow. |
| 11 | Manage access and routing as admin | In progress | Account directory, role/active changes, account audit, concurrency and last-admin protection implemented and student-tested; team management verified locally; category management verified locally. |
| 12 | Review operations as admin | In progress | Audit and escalation visible; archive/restore accepted in demo; reconciled dashboard counts accepted in demo. |
| 13 | Choose how I receive ticket updates | Planned | Per-event in-app/email preferences and independent delivery. |
| 14 | Report a recurring issue | Complete | Reopen before 168 hours or submit linked follow-up, retain prior resolutions. |
| 15 | Route and assign tickets | Complete | Category routing, agent claim and admin assign/reassign verified locally, including cross-team visibility and version protection. |
| 16 | Prevent missed resolution deadlines | In progress | SLA timing, reminders and escalations implemented; personal notification preferences remain. |
| 17 | Analyze support performance | Planned | Admin-only metrics, trends, layouts and Excel summaries. |
| 18 | Personalize my workspace | Planned | Appearance preferences, navigation, responsive/keyboard and persistence checks. |

## Roadmap

The phases are delivery milestones. The ordering follows implementation dependencies rather than the original 12-week calendar.

| Phase | Status | Deliverables and exit criteria |
|---|---|---|
| 1. Requirements and architecture | Complete | User stories, permissions, ERD/design, API sketches and wireframes. |
| 2. Local full-stack foundation | Complete for local development | Next.js + FastAPI + PostgreSQL, seed accounts, migrations, health checks, RLS tests. Containerized setup and CI are tracked in phase 7. |
| 3. Core ticket lifecycle | Complete | Create, read, route, claim, start, triage, resolve, reopen/follow-up; all three roles demonstrate allowed operations. |
| 4. Search, filters, export and audit | Complete for local development | Scoped search and Excel export, audit history, live typing, all planned filters, eight server-side sort choices and URL persistence tested. Wider navigation and private-note non-disclosure remain follow-up acceptance checks. |
| 5. Collaboration and evidence | Complete for local development | Public replies, staff-only notes and attachment upload/download verified, including role isolation, closed-ticket behavior and search/export exclusion. Production evidence storage and scanning remain required before release. |
| 6. Production identity and administration | **In progress** | Entra ID, account mapping, admin CRUD, role changes, team assignment/reassignment, archive/restore, operational counts and audit. |
| 7. Quality and delivery automation | In progress | 7.1–7.5 CI, lint/audit, container, Azurite and initial browser checks passed. 7.6 passed all 38 local scenarios in Chromium, WebKit and Firefox; the expanded hosted run passed all eight jobs on commit `349f084`. The student reported manual accessibility passed. Phase 7.7 pooled connection isolation and all eight hosted jobs passed on `bb67db6`. Optional Kendo rendering and other security hardening remain. |
| 8. First web release | In preparation | Explicit Azure staging configuration, runtime sign-in and fail-closed production proxy are implemented for fictional data. Azure resources, live verification, telemetry, secrets, backups, recovery/rollback and full role-based demo remain. See [staging preparation](docs/staging.md). |
| 9. Expanded experience | Later milestone | Notification settings and email, performance analytics and exports, saved widget layouts, appearance preferences, wider navigation, mobile client reusing the API. |

### Next implementation sequence

1. **Complete:** Public ticket replies, staff-only notes and local ticket evidence, with student-confirmed migration, database scope and browser acceptance.
2. **Complete:** Admin assignment and reassignment, including migration 0022, fictional Network agent Kim, scope, version checks, SLA preservation and audit. Student confirmed testing.
3. **Complete:** Migration 0023 and local admin account management (role/active changes, account audit, version and last-admin protection). Student confirmed testing.
4. **Complete (Phase 6.3):** Migration 0024 and team/membership administration accepted locally.
5. **Complete (Phase 6.4):** Migration 0025, category routing, lifecycle and audit accepted locally. Next: Entra ID.
6. **Phase 6.5 (live acceptance continues):** First live Microsoft sign-in, ticket creation and sign-out/sign-in accepted in the isolated development environment. The owner-only first administrator bootstrap, migration 0027 rollback lab and audit view passed student acceptance. Complete the remaining demo regression/rollback and live denial/renewal/role checks when test members can enroll in MFA; archive/restore has since passed acceptance in the separate demo environment. See [Entra development setup](docs/entra-development.md).
7. **Complete in demo (Phase 6.7):** Reconciled admin queue counts and card-to-filter navigation passed student-reported testing. Next planned milestone is Phase 7 quality and delivery automation; full historical analytics remain a separate expanded experience. Phase 6.6 closed-ticket archive/restore passed student-reported demo acceptance (migration 0028, rollback lab and browser tests). Before accepting actual files, implement private Azure Blob storage, quarantine, scanning, quotas and lifecycle cleanup.

8. **Complete (Phase 7.1):** API and frontend tests, TypeScript, compilation, fresh migrations and SQL permission labs run in GitHub Actions. All three jobs passed student-reported hosted validation on commit `88d629d`. See [CI guide](docs/ci.md).
9. **Complete (Phase 7.2):** Ruff and ESLint linting, pip-audit and pnpm audit passed student-reported hosted validation (five jobs, commit `ed15728`). Five pre-existing React effect-state errors have a file-specific suppression baseline; two hook dependency warnings remain visible. See [quality and security guide](docs/quality-security.md).
10. **Complete (Phase 7.3):** Package the API and production-mode frontend as non-root Docker images, run PostgreSQL 18 in an isolated named volume, apply migrations with a separate owner, and smoke-test readiness and fail-closed authentication. The local Mac smoke test and all six hosted jobs passed (student reported, commit `9445751`). The current development sign-in remains host-only. See [container guide](docs/containers.md).
11. **Complete (Phase 7.4):** Private Azurite Blob storage, integrity checks and short-lived, single-object create grants passed native emulator and student-reported Docker and seven-job CI acceptance. See [storage development guide](docs/azurite.md).
12. **Complete (Phase 7.5):** Four Playwright Chromium regression scenarios cover requester isolation, live search, filters, staff-only notes, restricted routes and admin count navigation against a disposable migrated database. Test discovery, lint, TypeScript, frontend unit tests, dependency audit and the student-reported local end-to-end run (4/4 in 14.4 seconds) passed, and the student confirmed all eight hosted CI jobs passed. See [browser testing guide](docs/browser-testing.md).
13. **Automated checks verified (Phase 7.6):** Responsive layout, visible keyboard focus, labeled scrollable tables, skip navigation, and axe-core WCAG A/AA scans; the expanded 38-scenario suite passed locally on Chromium, WebKit and Firefox. GitHub Actions run #10 passed all eight jobs on `349f084`, including hosted Chromium regressions. The student reported the manual VoiceOver/zoom checklist passed; Kendo and live Entra verification remain outstanding. See [accessibility guide](docs/accessibility.md) and [test report](docs/playwright-test-report.md).

14. **Verified (Phase 7.7):** Reset HelpDesk session settings before a pooled database connection is reused and check requester, agent and admin isolation across commit, rollback, concurrent checkout and mistaken session-level settings against a disposable PostgreSQL database. The existing 346 API tests passed locally; [GitHub Actions run #15](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/52195165744) passed all eight jobs, including the new integration check, on `bb67db6`. See [RLS guide](docs/rls.md).

See [design](docs/design.md) for the target architecture and [requirements](docs/requirements.md) for detailed workflow decisions.

## Technical architecture

```mermaid
flowchart LR
  Web["Next.js / React"] --> Proxy["Next.js dev route handlers"]
  Proxy --> API["FastAPI /api/v1"]
  API --> DB["PostgreSQL + RLS"]
  Worker["Python deadline worker"] --> DB
```

| Layer | Current stack |
|---|---|
| Frontend | Next.js 16.4.5, React 19.2.4, TypeScript 5.9.3, pnpm 11.5.2, CSS, optional KendoReact Grid 15.1.0 and Meridian theme |
| API | Python 3.14, FastAPI, Pydantic, Uvicorn, SQLAlchemy, psycopg |
| Database | PostgreSQL 18, Alembic, migration head `0028_ticket_archive` (0028 accepted in demo; live Entra acceptance remains separate) |
| Export | XlsxWriter |
| Tests and development | pytest, HTTPX, Node test runner, Swagger, Postman, SQL RLS lab, Git, GitHub and GitHub Actions (hosted CI accepted), Ruff, ESLint, pip-audit, pnpm audit |
| Identity | MSAL Browser 5.32.0, PyJWT cryptographic verification, fixed-tenant signing-key retrieval and database account mapping (development only) |
| Local infrastructure | Docker Compose, PostgreSQL 18, Azurite 3.37.0 (isolated local SDK rehearsal) |
| Later integrations | Production private Azure Blob Storage, Application Insights, Playwright |

The browser does not connect directly to PostgreSQL. The API validates inputs and sets an authenticated transaction-local identity; PostgreSQL RLS limits which rows each role can read. The development-only proxy and demo tokens are intentionally disabled in production.

## Repository guide

| Location | Contents |
|---|---|
| [DATABASE_REFERENCE.md](DATABASE_REFERENCE.md) | Implemented tables, columns, PostgreSQL types, functions and relationships. |
| [API_REFERENCE.md](API_REFERENCE.md) | Implemented HTTP routes, handler functions, inputs, access and outputs. |
| [LEARNING_LOG.md](LEARNING_LOG.md) | Learning milestones, code-reading notes and actual verification. |
| [api/](api/) | FastAPI routers, models, database migrations, seeds and automated tests. |
| [web/](web/) | Next.js pages, React components, styles and local proxy. |
| [docs/](docs/) | Requirements, backlog, design, proposed permissions and RLS lab. |
| [tests/rls/](tests/rls/) | Direct PostgreSQL isolation verification. |
| `infrastructure/`, `.github/workflows/` | Reserved for provisioning and CI. |

## Dependency requirements

| Component | Manifest | Installation |
|---|---|---|
| Python API (3.14) | [api/requirements.txt](api/requirements.txt) | `python -m pip install -r requirements.txt` from api/ |
| Python development and testing | [api/requirements-dev.lock](api/requirements-dev.lock) | `python -m pip install -r requirements-dev.lock` from api/ |
| Next.js frontend | [web/package.json](web/package.json) and [web/pnpm-lock.yaml](web/pnpm-lock.yaml) | `pnpm install --frozen-lockfile` from web/ |

The Python runtime manifest uses the existing lock as constraints, so retain both Python files when installing. The development lock also installs pytest and HTTPX. The frontend uses its standard Node package manifest and lockfile rather than a second requirements.txt. PostgreSQL 18 and Node are installed separately; pnpm is pinned to 11.5.2 in the frontend manifest.

## Run locally

For first-time setup, follow [API setup](api/README.md) to create a local database and separate owner/application roles, migrate with owner credentials, and load fictional seed accounts. The API and web processes must run in separate terminals.

**API (from the repository root):**

```sh
cd api
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
DEV_AUTH=1 DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m app.dev --prompt-password
```

Reuse an existing virtual environment. Enter the database password privately; the launcher prints fresh demo tokens. Swagger is available at http://127.0.0.1:8001/docs.

**Web (from the repository root):**

```sh
cd web
pnpm install --frozen-lockfile
pnpm dev
```

Open http://127.0.0.1:3000 and use a fresh Maya, Leo, Jo, Kim or Ari token. See [web setup](web/README.md) for pnpm and optional Kendo license instructions.

**Verify:**

```sh
# In api/
.venv/bin/python -m pytest -q
.venv/bin/python -m alembic heads

# In web/
node --test tests/ticket-query.test.mjs
pnpm typecheck
pnpm build
```

See [API reference](API_REFERENCE.md) for route contracts and [RLS lab](docs/rls.md) for reproducible database tests. Never commit credentials, tokens, local Postman data or Kendo license keys.

## Release demo

Maya submits a printer ticket. Jo triages, claims, starts and closes it with a public explanation. Leo searches for the ticket and receives zero matching records in the grid and Excel. Ari reviews the audit trail. Before release, extend this demo with private notes, authorized evidence, real sign-in and deployment smoke tests.

## Git workflow

Use feature branches, review changes and tests, merge through `develop` and promote stable releases to `main`. Phase 6.4 category management is the last merged stable checkpoint; Phase 6.5 has a student-confirmed live requester milestone, with broader acceptance still open. Phase 6.6 is student-accepted in demo and stacked on the unmerged identity feature; hold the merge until the remaining identity acceptance checks pass. See Git history for the implementation and documentation checkpoints. Stage only intended files; do not include local Postman workspaces or secrets.
