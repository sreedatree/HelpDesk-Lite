# API reference

Implemented HelpDesk Lite FastAPI routes and their Python functions. The local base URL is `http://127.0.0.1:8001`; open [Swagger](http://127.0.0.1:8001/docs) for the running OpenAPI contract. [API setup and tests](api/README.md) has reproducible examples.

Use a fresh local bearer token for all versioned routes. Tokens identify fictional users in development only. Opt-in Entra API authentication and browser sign-in are implemented for development verification on separate port 8002; the first live requester sign-in, ticket creation and sign-out/sign-in passed student testing. Broader acceptance and production release are pending. The Next.js development proxy forwards `/api/local/...` to `/api/v1/...`; Swagger/Postman can call FastAPI directly.

## Service and account

| Method and path | Python handler | Purpose / output |
|---|---|---|
| GET `/health` | [`health()`](api/app/main.py) | Process check, 200 with status ok; no authentication. |
| GET `/ready` | [`readiness()`](api/app/main.py) | Database connectivity, 200 ready or 503 unavailable; no authentication. |
| GET `/api/v1/me` | [`get_current_account()`](api/app/identity.py) | Returns authenticated account UUID and role. |
| GET `/api/v1/me/preferences` | [`read_preferences()`](api/app/workspace_preferences.py) | Current authenticated user’s theme, density and sidebar state; defaults if no row. |
| PATCH `/api/v1/me/preferences` | [`update_preferences()`](api/app/workspace_preferences.py) | Atomically updates one or more known fields for the current user only; returns all saved settings. |
| GET `/api/v1/categories` | [`list_categories()`](api/app/categories.py) | Active categories with active routing teams, returning ID and name. |

## Public ticket replies (migration 0019; locally verified)

Handlers in [api/app/ticket_comments.py](api/app/ticket_comments.py).

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/tickets/{ticket_id}/comments?page=1` | `list_ticket_comments()` | Authorized public conversation, newest first, 25 per page with has_next. |
| POST `/api/v1/tickets/{ticket_id}/comments` | `add_ticket_comment()` | Post a reply with JSON request_id (UUID) and body (1–5000 characters); 201 new, 200 identical retry. |

Public replies return id, author_name, author_role, body and created_at. No author or visibility fields are accepted as input. All roles are scoped to the parent ticket; hidden tickets return 404, closed ticket posting or conflicting retry returns 409. Closed-ticket history is readable. Replies do not update ticket version or SLA. Staff-only notes use the separate routes below; attachments use the separate local evidence endpoints.

## Internal ticket notes (migration 0020; locally verified)

Handlers in [api/app/ticket_internal_notes.py](api/app/ticket_internal_notes.py).

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/tickets/{ticket_id}/internal-notes?page=1` | `list_internal_notes()` | Staff-only notes, newest first, 25 per page with has_next. |
| POST `/api/v1/tickets/{ticket_id}/internal-notes` | `add_internal_note()` | Staff-only append with JSON request_id (UUID) and body (1–5000 characters); 201 new, 200 safe identical retry. |

Both routes require agent/admin role before consulting the ticket and return 403 for requesters. Staff outside the parent ticket scope receive 404. New notes on visible Closed tickets and conflicting retry keys return 409. Response fields: id, author_name, author_role, body, created_at. Successful responses use Cache-Control: no-store. Notes are never returned by the public comments or ordinary ticket detail routes, included in search/Excel, or sent as notifications.

## Tickets

All ticket handlers below are in [`api/app/tickets.py`](api/app/tickets.py). All visible queue results are restricted by RLS.

| Method and path | Python handler | Purpose / access / success |
|---|---|---|
| GET `/api/v1/tickets` | `list_tickets()` | Page of authorized ticket summaries and total; all roles, 200. |
| GET `/api/v1/tickets/filter-options` | `list_ticket_filter_options()` | Returns four arrays (`teams`, `categories`, `requesters`, `assignees`) of objects with `id` (UUID) and `name` (label) for the caller's entire visible queue, independent of current search and pagination. All roles, 200. |
| GET `/api/v1/tickets/export.xlsx` | `export_tickets()` | Real XLSX of all authorized matching rows in queue order; all roles, 200. |
| POST `/api/v1/tickets` | `submit_ticket()` | Requester creates a ticket; 201 new or 200 safe retry. |
| GET `/api/v1/tickets/{ticket_id}` | `get_ticket()` | Authorized detail including description, public history and resolution; 200. |
| POST `/api/v1/tickets/{ticket_id}/claim` | `claim_ticket()` | Eligible team agent claims an unassigned open ticket; 200. |
| POST `/api/v1/tickets/{ticket_id}/start` | `start_ticket()` | Assigned agent starts work; 200. |
| POST `/api/v1/tickets/{ticket_id}/resolve` | `resolve_ticket()` | Assigned agent closes in-progress ticket with public resolution; 200. |
| POST `/api/v1/tickets/{ticket_id}/reopen` | `reopen_ticket()` | Original requester reopens an eligible closed ticket before 168 hours; 200. |
| POST `/api/v1/tickets/{ticket_id}/follow-ups` | `submit_followup()` | Original requester creates a linked ticket at or after reopening deadline; 201 new or 200 safe retry. |
| PATCH `/api/v1/tickets/{ticket_id}` | `update_ticket_priority()` | Authorized agent or admin sets priority for a working ticket; 200. |

### List and workbook query parameters

| Parameter | Type / values | Behavior |
|---|---|---|
| `q` | Optional string, max 120 characters, no NUL | Case-insensitive literal substring in title/description, or exact complete UUID. |
| `status` | `open`, `in_progress`, `closed` | Omit for all statuses. |
| `priority` | `low`, `normal`, `high`, `awaiting_triage` | Omit for all priorities; awaiting triage matches SQL NULL. |
| `team_id` | Optional UUID | Matches the ticket routing team; omitted includes any authorized team. Unknown or out-of-scope UUID returns zero matches; malformed UUID returns 422. |
| `category_id` | Optional UUID | Matches the ticket category; omitted includes any authorized category. Unknown or out-of-scope UUID returns zero matches; malformed UUID returns 422. |
| `requester_id` | Optional UUID | Match tickets submitted by that user. |
| `assignee_id` | Optional UUID or `unassigned` | Match tickets assigned to the user, or tickets with SQL NULL assignee. |
| `updated_from` | Optional ISO date (YYYY-MM-DD) | Last updated on or after this UTC calendar date. |
| `updated_to` | Optional ISO date (YYYY-MM-DD) | Last updated through this UTC calendar date, inclusive (must be before 9999-12-31). |
| `overdue_only` | Boolean, default false | True returns working tickets at or beyond the deadline. |
| `sort` | `updated_desc` (default), `updated_asc`, `title_asc`, `title_desc`, `priority_desc`, `priority_asc`, `status_asc`, `status_desc` | Sort all authorized matching rows before pagination; workbook uses the same ordering. |
| `page` | Integer >= 1, default 1, max 2147483647 | List only; export includes all pages. |
| `page_size` | Integer 1–100, default 25 | List only. |

People parameters do not widen the caller’s access. Malformed values return 422; inaccessible UUIDs return zero matches. Date bounds independently support open-ended ranges. The end date is converted to the exclusive next UTC midnight, and malformed or reversed ranges return 422. Dates apply to the same RLS-scoped rows in the list, count and Excel export. Filters combine with AND. The default order remains updated_at descending; title order is case-insensitive, priority follows low/normal/high with awaiting triage always last, and status follows open/in progress/closed. All orders use ID descending for ties. Invalid sort values return 422. Export returns a workbook with headers even for zero matches, and rejects more than 50,000 matching rows (422). Example: `GET /api/v1/tickets?q=printer&status=open&priority=awaiting_triage`.

The browser synchronizes its applied query, selected filters, sort and page with a shareable URL; see [saved queue links](web/README.md#saved-queue-links). This does not create a new API endpoint or change authentication. The list and export use the same allowlisted filter and sort values.

Ticket summaries include `id, title, impact, status, priority, category_id, team_id, requester_id, assignee_id, created_at, updated_at, version, due_at, is_overdue`. List wraps summaries in `items, total, page, page_size`. Detail adds `description, resolution, resolution_history, public_history, reopen_deadline, follow_up_of_id`.

### Write request bodies

| Action | JSON fields |
|---|---|
| Create / linked follow-up | `request_id` (UUID retry key), `title` (1–120), `description` (1–5000), `category_id` (UUID), `impact` (minor, workaround, blocked). Server derives ownership, routing and ticket ID. |
| Claim / start / reopen | `version` (positive integer from the current ticket detail). |
| Resolve | `version`, `resolution` (1–5000 characters). |
| Priority | `version`, `priority` (low, normal, high). Awaiting triage is a list filter, not a valid priority write. |

## Ticket attachments (migration 0021; local acceptance confirmed)

Handlers in [api/app/ticket_attachments.py](api/app/ticket_attachments.py).

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/tickets/{ticket_id}/attachments?page=1` | `list_attachments()` | Scoped metadata, 25 per page, newest first; id, uploader_name, file_name, content_type, size_bytes, created_at. |
| POST `/api/v1/tickets/{ticket_id}/attachments?request_id=UUID&file_name=NAME` | `upload_attachment()` | Raw binary body (application/octet-stream); PNG, JPEG or PDF up to 5 MiB; 201 new or 200 equivalent retry. |
| GET `/api/v1/tickets/{ticket_id}/attachments/{attachment_id}/download` | `download_attachment()` | Recheck scoped parent and attachment, verify stored bytes, return non-cacheable forced download. |

All roles may upload to their visible working tickets and download from visible working or closed tickets. Hidden records return 404; new upload to a closed ticket or conflicting retry returns 409; empty or invalid name 422, oversized 413, unsupported or mismatched format 415. This is synthetic local testing only, not production Azure Blob or malware screening.

## Admin assignment (migration 0022; local acceptance confirmed)

Handlers in [api/app/ticket_assignment.py](api/app/ticket_assignment.py).

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/tickets/assignment-agents` | `list_assignment_agents()` | Admin-only active agents, sorted by name; returns `id` (UUID), `name` (string), not account or contact details. |
| POST `/api/v1/tickets/{ticket_id}/assign` | `assign_ticket()` | Admin-only version-checked assignment to an active agent. Body: `version` (positive integer), `assignee_id` (UUID). Returns updated TicketDetail (200). |

Open and In progress tickets may be assigned across teams. Routing, priority, status and SLA are unchanged. A real reassignment increments version and records old/new assignee IDs and names in the same transaction. Selecting the current agent with the current version returns the existing detail without a duplicate event. Non-admins receive 403; missing/archived ticket 404; closed or stale ticket 409; invalid or inactive assignee 422; missing migration 503. No unassignment or notification delivery in this slice.

## Admin accounts (migration 0023; student-confirmed local acceptance)

Handlers in [admin_accounts.py](api/app/admin_accounts.py). All routes require an active administrator and use non-cacheable responses. No email, Entra IDs or tenant IDs are exposed by the directory.

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/admin/accounts?page=1&q=Maya` | `list_accounts()` | Search registered display names literally and case-insensitively; ordered 25-row page with `items` and `has_next`. Each item contains `id`, `name`, `role`, `is_active`, `version`. |
| PATCH `/api/v1/admin/accounts/{account_id}` | `change_account()` | Version-checked update of role and active flag. Strict JSON: `version` (positive integer), `role` (requester/agent/admin), `is_active` (boolean). Returns updated account. |
| GET `/api/v1/admin/accounts/{account_id}/audit?page=1` | `list_audit()` | Per-account audit page, newest first; event ID, actor/target IDs and name snapshots, changed_fields and occurred_at. |

Non-admins receive 403, unknown account 404, stale version or last-active-admin removal 409, invalid input 422, missing migration 503. Identical current-version writes do not change the account or append audit. Changes take effect on the next authenticated API request. Deactivated accounts cannot use valid demo tokens until reactivated; roles are reloaded on every request. No account creation, deletion, email/identity editing or automatic ticket reassignment. Team membership data remains unchanged and applies only in the appropriate role.

## Audit and deadlines

| Method and path | Python handler | Purpose / access |
|---|---|---|
| GET `/api/v1/tickets/{ticket_id}/audit` | [`list_ticket_audit()`](api/app/ticket_audit.py) | Admin only; paginated events (25 per page, optional page >= 1) with action, actor name, time and changed fields; returns items and has_next. |
| GET `/api/v1/deadline-reminders` | [`list_deadline_reminders()`](api/app/deadline_reminders.py) | Agent only; latest 25 authorized reminders for that agent. |
| POST `/api/v1/deadline-reminders/check` | [`run_deadline_check()`](api/app/deadline_reminders.py) | Agent only; creates eligible reminders and returns created_count and reminders. No body. |
| GET `/api/v1/deadline-escalations` | [`list_deadline_escalations()`](api/app/deadline_escalations.py) | Admin only; up to 25 recorded, currently overdue ticket cycles, earliest due first. |

FastAPI also serves generated `/docs`, `/redoc` and `/openapi.json`; these describe the API, not ticket business actions.

## Important helper functions

| Function | Source | Purpose |
|---|---|---|
| `create_app()`, `lifespan()` | [main.py](api/app/main.py) | Register routers and manage database-engine lifecycle. |
| `require_account()` | [identity.py](api/app/identity.py) | Reject requests without verified account state. |
| `set_ticket_identity()` | [tickets.py](api/app/tickets.py) | Set transaction-local identity and role using bound SQL values. |
| `ticket_list_filters()` | tickets.py | Build shared parameterized conditions for search, status, priority, team, category, requester, assignee and overdue. |
| `read_ticket_page()` | tickets.py | Read count and page within the same repeatable-read transaction. |
| `read_ticket_detail()` | tickets.py | Load authorized detail and public histories. |
| `find_submission()`, `create_ticket()` | tickets.py | Recognize safe retries and save a new ticket. |
| `require_followup_original()` | tickets.py | Validate original ticket and reopening deadline. |
| `claim_open_ticket()`, `start_assigned_ticket()` | tickets.py | Conditional state changes with version checks and audit. |
| `close_assigned_ticket()`, `reopen_closed_ticket()`, `change_ticket_priority()` | tickets.py | Apply authorized workflow changes and record history atomically. |
| `write_ticket_workbook()` | [ticket_workbook.py](api/app/ticket_workbook.py) | Build XLSX with text-safe cell writing. |
| `read_reminders()`, `check_deadline_reminders()`, `reminder_storage()` | [deadline_reminders.py](api/app/deadline_reminders.py) | Enforce agent scope, read existing reminders and insert qualifying reminders. |
| `forwardLocalRequest()` | [proxy.ts](web/app/api/local/proxy.ts) | Development-only bearer-token forwarding, allowlisted queries, JSON or binary responses. |

The separate [deadline worker](api/app/reminder_worker.py) calls database functions for scheduled reminders and escalations; it is not an HTTP endpoint.

## Common response codes

| Code | Meaning |
|---|---|
| 200 | Successful read/update or equivalent submission retry; empty filtered list also returns 200. |
| 201 | New ticket created. |
| 401 | Missing or invalid authentication. |
| 403 | Signed-in account lacks permission or is inactive. |
| 404 | Record missing or hidden by scope. |
| 409 | Stale version, state conflict, or changed retry payload. |
| 422 | Invalid request/query or export above limit. |
| 503 | Database/service unavailable or required migration missing. |

Future production evidence completion, account provisioning, team/category administration, notification preferences and analytics endpoints are not listed as implemented.


## Admin teams (migration 0024; student-confirmed local acceptance)

Handlers in [admin_teams.py](api/app/admin_teams.py). All require an active admin, and responses are non-cacheable. Directory, roster and audit pages contain `items` and `has_next` (25 rows per page).

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/admin/teams?page=1&q=Network` | `list_teams()` | Literal name search; team ID, name, active flag and version. |
| POST `/api/v1/admin/teams` | `create_team()` | Create active team with server-generated UUID; body `{"name":"Library IT"}`; 201. |
| PATCH `/api/v1/admin/teams/{team_id}` | `change_team()` | Body: name, is_active (boolean), version (positive integer); rename or activate/deactivate. |
| GET `/api/v1/admin/teams/{team_id}/members?page=1` | `list_members()` | Roster including dormant members; account ID, display name, role and active flag. |
| PATCH `/api/v1/admin/teams/{team_id}/members/{user_id}` | `change_membership()` | Body: version, is_member (boolean); add or remove a membership; returns team with current version. |
| GET `/api/v1/admin/teams/{team_id}/audit?page=1` | `list_audit()` | Actor, event action, details and time. |

Existing assignment-agent directory supplies eligible active agents. Duplicate case-insensitive names, stale versions and active-category deactivation return 409. Non-admins receive 403, missing team 404, invalid add/input 422, missing migration 503. Identical current-version changes are no-ops. No hard deletion, ticket reassignment or category routing changes.


## Admin categories (migration 0025; locally verified)

Handlers in [admin_categories.py](api/app/admin_categories.py). All require an active admin and return non-cacheable responses.

| Method and path | Handler | Purpose |
|---|---|---|
| GET `/api/v1/admin/categories?page=1&q=Software` | `list_categories()` | Admin-only directory with category ID, name, team ID/name/active flag, category active flag and version. Pages of 25. |
| GET `/api/v1/admin/categories/routing-teams` | `list_routing_teams()` | Active team ID/name options. |
| POST `/api/v1/admin/categories` | `create_category()` | Body: name, team_id. Create active category; 201. |
| PATCH `/api/v1/admin/categories/{category_id}` | `change_category()` | Body: name, team_id, is_active, version. Version-checked rename/route/status. |
| GET `/api/v1/admin/categories/{category_id}/audit?page=1` | `list_audit()` | Paginated actor, action, before/after configuration and time. |

Non-admins receive 403, missing category 404, duplicate names/stale versions 409, invalid input/routing team 422, missing migration 503. Current-version identical writes are no-ops. Public GET /api/v1/categories remains scoped to active categories on active teams. Existing ticket routes and direct assignments are not rewritten.

## Entra identity (Phase 6.5; first live requester milestone accepted)

No new HTTP route: existing protected routes use `require_account()`. In Entra mode, `EntraVerifier.verify()` validates the signed delegated API token, and `authenticate()` loads or provisions the account using migration 0026. GET /api/v1/me returns the current database account ID and role (no-store). Invalid token: 401; inactive account: 403; unavailable signing keys or account storage: 503. The demo mode remains separate on port 8001; Entra development serves port 8002. The API rejects Entra startup without the isolated loopback database and restricted app role. The development proxy forwards tokens only to the configured mode’s fixed port. See [Entra setup and acceptance](docs/entra-development.md) for remaining denial and renewal tests.

### First administrator setup (migration 0027; student-confirmed live acceptance)

No bootstrap HTTP route exists. A local database-owner script checks an already provisioned Entra identity and calls the owner-only function after explicit confirmation. Ordinary account administration remains unchanged; account audit responses now allow a null actor_id for the one-time database operator event, with actor_name "Database owner bootstrap". All normal admin changes retain an application actor ID.

### Ticket archive (Phase 6.6; migration 0028, student-accepted in demo)

| Method | Endpoint | Function |
|---|---|---|
| GET | `/api/v1/tickets/archived?page=1` | Active admin only; returns up to 25 archived ticket summaries (ID, title, status, version, archived_at, archived_by) and has_next. |
| POST | `/api/v1/tickets/{ticket_id}/archive` | Active admin only; body `{"version":1}`; archive a closed, visible ticket. Returns ID and archived=true. |
| POST | `/api/v1/tickets/{ticket_id}/restore` | Active admin only; body with current version; restore an archived ticket. Returns ID and archived=false. |

Unauthenticated callers receive 401; non-admins receive 403; missing tickets 404; stale versions, ineligible state or repeated changes 409; malformed input 422; unavailable migration/storage 503. List and actions are no-store. Ordinary ticket reads, exports and filters exclude archived records. Existing admin audit shows both events after restore; the archive list shows the most recent archive actor and time.

### Admin operational counts (Phase 6.7; student-accepted in demo)

| Method | Endpoint | Function |
|---|---|---|
| GET | `/api/v1/tickets/operational-counts` | Active admin only. Returns as_of, total, open, in_progress, closed, overdue, low, normal, high and awaiting_triage as one current, non-archived queue snapshot. |

The entire queue is counted, not only the current page or filters. Overdue uses the same working-ticket deadline rule as the normal list. Awaiting triage means null priority; each priority and status partition reconciles independently. No request filters, PII or ticket details returned. No-store; unauthenticated callers receive 401, non-admins 403, unavailable database 503. No additional database migration required.

## Workspace appearance preferences (migration 0029)

`GET /api/v1/me/preferences` returns `{"theme":"system","density":"comfortable","sidebar_collapsed":false}` by default. `PATCH` accepts any nonempty subset of these three fields: theme `system`, `light`, or `dark`; density `comfortable` or `compact`; sidebar_collapsed a JSON boolean. Nulls, unknown fields (including user_id), invalid choices and empty changes return 422. Unauthenticated requests return 401; inactive or denied accounts remain subject to normal authentication. Storage unavailable returns 503. Both successful responses are `Cache-Control: no-store`. The current account ID comes from authentication, not the request; admin cannot access other accounts’ preferences. PostgreSQL enforces the same owner restriction. The web proxy exposes `/api/local/me/preferences` in the same allowed environments as other authenticated routes. No tokens are stored with preferences.
