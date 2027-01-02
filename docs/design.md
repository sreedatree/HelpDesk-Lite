# Web design for review
**January 1, 2027 redesign decisions (approved, first implementation underway).** Use an original modern minimal visual style with a single violet accent. Introduce a shared collapsible sidebar, separate Dashboard, Tickets, admin management and Settings pages, and a ticket details route with back navigation in the same tab. Preserve filters, results paging, session continuity and role permissions. The activity timeline should use plain-language descriptions and expandable authorized audit details. Offer light/dark/system appearance, comfortable/compact density and sidebar preferences, persisted per user. Test responsive reflow, keyboard focus, reduced motion, contrast and preference isolation. Notifications and expanded analytics remain later milestones; do not display nonfunctional controls.

The first implementation adds shared session/layout, a collapsible sidebar, dedicated workspace routes and a preliminary violet accent. All 42 local Chromium scenarios passed on January 2, 2027. Manual review, updated Firefox/WebKit testing and live identity verification are still pending. The student approved the initial layout. A subsequent ticket activity increment adds newest-first cards for public resolution history and a separate administrator-only audit timeline, with readable before/after summaries, technical detail disclosures and retry/pagination. Its browser acceptance is pending. A following increment implements appearance persistence using current-account GET/PATCH `/me/preferences` and migration 0029 with owner-only RLS. Theme, density and navigation state are independent of authentication; the system theme follows the OS, explicit choices override it. Save failures are shown, and choices can be reset. The shared palette uses violet plus semantic success/warning/error colors. Browser and live database verification remain pending. The sections below retain the original design sketches and proposed API contracts; they are not claims of implemented features.

## Shared layout

Use a collapsible sidebar and a header with search, notifications and account settings. Above the ticket grid, show Open, In progress and Closed counts scoped to the signed-in user. Each card applies the corresponding status filter. On phones, use a navigation drawer, stacked ticket summaries and full-width forms. Keep filters and actions available.

Apply shared color, spacing and focus styles through Meridian and the local UI wrappers. Use Tailwind for responsive layouts. Respect system color and reduced-motion preferences. Keep charts, dialogs and dropdowns legible in both themes.

## Five screen sketches
1. **Sign in** · Campus IT heading, Microsoft button, access denied help, retry. Show a labeled test account picker only in local simulation.
2. **Tickets** · Global search and New ticket above a filter bar. Grid shows ID, title, impact, priority, status, team and updated time. Footer shows count, pagination and Excel. On phones show stacked summaries.
3. **New ticket** · Title, category, required impact and description above Submit and Cancel. Show field errors next to controls. Open the saved ticket for evidence upload.
4. **Ticket detail** · Status, owner, reported impact and staff priority selector above description, evidence and chronological conversation. Separate public reply from staff-only note. Show conflict recovery beside the draft.
5. **Admin** · Counts by status link to filtered tickets. Tabs for users, teams, categories and audit history.

For every screen cover loading, empty, error and keyboard states. Use visible focus, labels and text alongside status colors.

## Stack and missing pieces
Use the requested versions as targets pending registry and peer checks. Pin pnpm 11.5.2 and a compatible Node runtime, commit the lockfile and run license:activate before dev and build. Keep the Kendo license out of Git and client bundles.
- Web uses Next.js 16.4.5 App Router, Turbopack dev, React and DOM 19.2.4, TypeScript 5.9.3, React types 19.3 and Node types 20. Wrap KendoReact 15.1.0 in components/ui with Meridian 14.5.0, data-query 1.7.4, SVG icons 5.5.0 and licensing 1.13.1. Use Tailwind 4.3.3 via PostCSS for layout and Lucide 1.48.0 for icons.
- MSAL browser 5.23.0 and React 5.7.1, Azure Storage Blob 12.34.0, Application Insights web 3.4.4 and Node 3.16.0. Add Python tracing separately via OpenTelemetry.
- API uses FastAPI, Pydantic, SQLAlchemy 2, psycopg, Alembic, JWT verification with cryptography, Azure Blob SDK and XlsxWriter. Use a Python lockfile, pytest, HTTPX, Ruff and a Python dependency audit.
- CI runs ESLint 9.39.5 with Next config, tsc --noEmit, Vitest 4.1.12 with jsdom 30, Testing Library React 16.3, jest-dom 7 and V8 coverage, pnpm audit --audit-level high, Python checks, fresh PostgreSQL migrations and isolation tests, then Playwright 1.63.0 Chromium. Serve reports locally on loopback. Keep reports private.

## Data model to draw
Users have a unique Entra object ID within the school tenant, role and active flag. Users join teams through team_members. Each category routes new tickets to one team. Tickets reference requester, category, team and optional assignee. Store required impact (minor, workaround, blocked), nullable priority (low, normal, high), status, timestamps, deletion time, version and indexed search vector. Comments and attachments belong to one ticket. Notifications belong to one recipient with a unique event key. Audit entries identify actor, record, action, time and changed fields.

## API sketch under /api/v1
| Method and path | Contract |
|---|---|
| GET /me | Return mapped user and effective role |
| GET or PATCH /me/appearance | Current user only. Validate theme (system/light/dark), density (comfortable/compact) and sidebar_collapsed (boolean). Store one row per user under owner-only RLS. Reset by saving defaults. |
| POST /tickets | Accept title 1–120, description 1–5000, category_id and required impact (minor/workaround/blocked). Reject priority with 422. Return 201 with null priority |
| GET /tickets | q, status, priority (untriaged matches null), team, from, to, sort, page, page_size. Return items and total. Default 25, max 100 |
| GET /tickets/export.xlsx | Same authorized query and sort without paging. Reject over 50,000 rows and suggest filters |
| GET or PATCH /tickets/{id} | Read or update allowed fields with version. Only in-scope agents and admins may set priority (low/normal/high). Preserve reported impact. Return 409 on stale version |
| POST /tickets/{id}/reopen | Original requester only. Require current version. Return 200 with reopened ticket or 409 for stale version, wrong state or expired window |
| POST /tickets/{id}/follow-ups | After expiry, validate normal creation fields and original ownership. Return 201 with linked ticket or 409 if premature |
| DELETE /tickets/{id}, POST /tickets/{id}/restore | Admin only, soft deletion |
| POST /tickets/{id}/comments | Body and staff-only internal flag |
| POST /tickets/{id}/uploads, POST /uploads/{id}/complete | Authorize upload then verify stored object |
| GET /attachments/{id}/download | Check current ticket access before issuing temporary read access |
| GET /notifications | Current recipient only |
| GET or PATCH /me/notification-preferences | Read or update only the signed-in user’s event and channel settings. Accept known event names and boolean channel flags only |
| GET /admin/summary, /admin/audit | Admin aggregates and paged history |
| POST /me/provision | Validate Microsoft identity and eligibility. Return the new or existing active account |
| GET /admin/users, PATCH /admin/users/{id} | Admin lists users and changes roles or active status |
| GET, POST, PATCH /admin/teams, /admin/categories | Admin lists, creates and updates by ID |

Use a stable ID tie-breaker, allowlisted sort keys and UTC dates with exclusive upper bounds. Search ID, title and description only. Write Excel strings explicitly as text, disable formula and URL inference and use constant-memory output. Errors carry a code, safe message, field errors and request ID.

## Trust boundaries and failure cases
- Browser sends an API access token. FastAPI validates signature, issuer, audience, tenant, expiry and scope. Map identity to active database user. Ignore client role and owner fields. Local fake accounts must be unavailable in deployed environments.
- Separate migration owner and runtime role. Runtime has no ownership, superuser or BYPASSRLS privileges. Set transaction-local app.user_id and app.role with bound parameters. Enable and force RLS on protected tables. Apply read and write policies, including parent checks for child records. Keep staff notes out of requester responses. Test policies independently of route checks.
- Agent scope is direct assignment or team membership. Agents may only claim unassigned Open tickets on their own team. Admins may assign or reassign active work. Open → In progress → Closed. POST /tickets/{id}/resolve requires a nonblank public resolution and current version to close. Save the resolution, closure time, actor and audit entry atomically. Notification delivery will be added separately. Reject direct requester status changes through PATCH with 403. Use the dedicated reopen action below. Admin can archive or restore. Audit changes in the same transaction.
- Private blob storage with a 10-minute single-object write grant. Start with PNG, JPEG and PDF up to 5 MiB. Verify actual bytes, size and object version before promotion from quarantine. Block unverified downloads. Add scanning before accepting real files.
- Limit request rates, restrict CORS to known origins, keep secrets server-side and omit ticket text, tokens and personal data from logs. Monitor latency, failed requests and job retries by correlation ID.

## Release rehearsal
Use Docker Compose locally with PostgreSQL and Azurite. For Azure staging, provision web and API hosts, managed PostgreSQL, private Blob storage, identity and telemetry. Set a budget alert. Back up, apply compatible migrations, deploy, smoke-test all roles and roll back to the previous image on failure. Practice restoring to a separate database. Without Azure, document the same rehearsal locally and identify untested cloud integrations.

## Decisions for the student
Record three short notes in docs/adr covering identity and role ownership, database isolation, and direct blob upload versus API upload. Include options, choice, tradeoff and a test. For phase two, reuse the API for mobile sign-in, my tickets, comments and camera uploads. Defer offline sync until conflict handling works.

## Recurring issues

Store closed_at as timestamptz and follow_up_of_id as a nullable foreign key to tickets.id. Only the follow-up endpoint may set the link. Never grant access through a link. Check visibility independently before showing related ticket details.

For either action, lock the original row and verify ownership under RLS. Return 404 for inaccessible or archived originals. Require Closed status and compare server time after locking against closed_at plus 168 hours. Before the deadline allow only reopening. At or after it allow only a linked follow-up for this recurrence. Return the deadline to the UI.

On reopen, transition Closed → Open, clear closed_at, increment version and audit the transition atomically. Preserve prior resolutions in the ticket history. On follow-up, use normal creation and retry rules, link to the original and leave it unchanged.

## Assignment API

Derive the team from the active category on creation. Reject client-supplied team or assignee fields on creation and generic updates. Show **Claim** on eligible queue rows and **Assign** or **Reassign** for admins.

- POST /tickets/{id}/claim takes the version only. Derive the agent from the authenticated user. Require team membership, Open status and a null assignee.
- POST /tickets/{id}/start takes the version only. The assigned agent can move an Open ticket to In progress without changing its assignment.
- POST /tickets/{id}/assign takes the version and an active agent ID. Require an admin and Open or In progress status. Direct assignments across teams preserve the original queue and follow the existing T3 visibility rule.

Use a single conditional update under RLS with the expected version and eligibility checks. Increment the version and audit the owner change in the same transaction. Leave status unchanged. Return 404 for hidden tickets, 403 for forbidden actions on visible tickets and 409 for conflicting updates. Refresh ownership on conflict without retrying automatically.

## Notification delivery

Add a bell to the shared header and a Settings panel with one row per event and separate In-app and Email checkboxes. Use the event list and defaults in [Decision 5](requirements.md).

Store one preference row per user and event type. Enforce owner-only access with RLS. Record events alongside ticket changes in the same transaction. A background worker checks current preferences and ticket access before delivery. Use a unique delivery key per event occurrence, recipient and channel so a second closure after reopening is a distinct event.

Retry failed channels independently with bounded retries. Use the delivery key for provider deduplication where supported. Test with a local inbox. Send only a generic event description and a sign-in-protected ticket link to the account’s verified address. Exclude ticket content, private notes and attachments. Recheck authorization when the link opens.

## Resolution tracking

1. Add nullable UTC start and due timestamps and a resolution cycle number to tickets. Apply the proposed targets in [Decision 6](requirements.md). Return due time and SLA state on list and detail responses. Support an overdue filter and an admin dashboard count using the same visibility rules. Show text labels alongside color.
2. Every minute, scan active, unarchived tickets with deadlines. Lock and recheck each eligible row. At or beyond the deadline, record an escalation instead of a reminder. Otherwise record a reminder once 75% of the target has elapsed. Use a unique key on ticket, cycle and event type. Route events through the existing notification worker and recheck eligibility before delivery.
3. On closure, record the outcome against the deadline even if the scan has not run. Retain it in history. Increment the cycle on reopening. Test boundaries, retries, reassignment and reopening with a controllable clock.

## Admin analytics rollout

1. Extend GET /admin/summary with from, to, team and category filters. Use the metric definitions in Decision 7. Record cycle start, closure time, deadline, team, category and assignee at closure in the same transaction as resolution. Group by UTC day and use exclusive end boundaries. Keep the live overdue queue separate from historical metrics.
2. Add interactive charts with table equivalents and keyboard controls. GET and PUT /me/dashboard-layout load and replace an ordered list of visible widget IDs. Require admin access and owner-only RLS. Validate against known widgets and reject duplicates.
3. GET /admin/report.xlsx reuses the summary query, filters and selected widgets. Generate aggregate sheets with XlsxWriter and write labels as literal text. Recheck admin access on every request and test both denied access and workbook totals.

## Local identity simulation

Keep Microsoft authentication as the default. Use a separate local entry point with explicit DEV_AUTH opt-in, loopback-only access and a dedicated seeded development database. Exclude the local identity provider from deployed builds. Reject incompatible configuration at startup.

The local picker selects a predefined fictional identity, never a role or arbitrary user ID. Replace the previous development session on switch, cancel outstanding requests, clear cached data and reload GET /me. Both identity providers feed the same user mapping and transaction-scoped RLS dependency. Keep local email in the test inbox.

Test the visibility matrix with each seeded account. Separately test invalid Microsoft tokens and verify that deployed builds expose no simulation endpoint.

## Account provisioning

Call POST /me/provision after Microsoft sign-in, before GET /me. Validate the API token and approved tenant on the server. Use the verified tenant and object IDs as a unique pair. Never infer eligibility from an email suffix. Local simulation uses only existing fixtures.

Insert a Requester if absent, then read the stored account in the same transaction. On a uniqueness conflict leave the existing role and active flag untouched. Return 403 for inactive accounts. Restrict provisioning to the authenticated identity. Reload active status, role and memberships before setting each request’s RLS context.

Serialize admin changes affecting the last active admin, check the remaining count and audit successful changes atomically. The initial setup command must fail if an active admin already exists and must audit the promotion.

See the [PostgreSQL schema and relationship diagrams](database.md) for tables, keys and lifecycle examples.

See the [ticket API contract](ticket-api.md) for request examples, error handling and checks for the first implementation.

See the [page wireframes](wireframes.md) for responsive layouts, actions and recovery states.

**January 2 visual checkpoint:** the student reviewed the combined interactive preview and approved the look for now. This does not establish the expanded browser suite, full per-role accessibility, cross-browser, or live Entra acceptance.
