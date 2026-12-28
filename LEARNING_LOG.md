# Learning log

For each change record the date, what you asked for, what needed correction, and how you verified it.

## December 17, 2026 | From submitting a ticket to starting work

### Database and access

I traced where the data lives in PostgreSQL and where the tables are defined in the Alembic migrations. A UUID is the type we use for IDs. A primary key makes sure each row has a unique ID, and a foreign key links rows across tables. For example, `tickets.requester_id` points to `users.id`. `NOT NULL` is the constraint that requires a value. In the Python migration, `nullable=False` is the argument that tells SQLAlchemy to generate that constraint.

I also learned why Jo needs a separate `team_members` table. One agent can belong to several teams, and the pair of team ID and user ID prevents duplicate memberships. The ticket indexes support different lookups depending on who is signed in. For example, the requester index helps find Maya’s tickets and order them by update time, with the ticket ID breaking ties. The partial indexes skip archived tickets.

### From Swagger to the web app

I used Swagger to try the API before testing the form. Submitting a new ticket returned `201`. Repeating the same request returned `200` because the API recognized the submission ID. In the web app, I submitted a ticket as Maya and switched to Leo to check that he couldn’t see it. FastAPI gets the requester from the signed-in account and PostgreSQL applies the row-level access rules.

I learned that the local FastAPI launcher creates fresh tokens each time it starts. Pasting a token into the UI lets it send requests as that test account. Refreshing the ticket list reuses the current token, while restarting the API makes the old tokens invalid.

### Agent workflow

Jo’s queue showed a Hardware ticket and a Network ticket assigned directly to her. **Lab network adapter** already had an assignee, so the **Claim ticket** button only appeared when I opened **Printer paper jam**, which was open and unassigned. Claiming and starting work are separate actions. I verified that **Start work** moved Jo’s assigned ticket from **Open** to **In progress**.

### What I learned from debugging

- When Swagger returned `503`, the API was answering but couldn’t connect to the database. Running `SELECT 1` as `helpdesk_app` helped check the database login separately.
- When the restart reported that port 8001 was already in use, the old API was still listening. I learned to stop the old process, confirm the new server is running, and use the token from that successful run.
- Swagger also helped check which version was running. If the new route was missing from the live docs, the button in the frontend couldn’t call it yet.

### Next checkpoint

Add **Resolve and close** so Jo can leave a public resolution and the requester can read it on the closed ticket.

## Database reference | Tables built so far

This covers the seven HelpDesk Lite tables defined through migration `0011_ticket_priority`. **PK** means primary key, **FK** means foreign key, and **nullable** means the value can be missing.

### `users`

Stores the accounts that request support, work tickets, or administer the app.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK. The app uses this ID to identify a user and link their tickets. |
| `tenant_id` | UUID | Identifies the Microsoft Entra organization. |
| `entra_oid` | UUID | Identifies the account within that organization. The pair `(tenant_id, entra_oid)` is unique. |
| `display_name` | TEXT | Name shown in the app. |
| `verified_email` | TEXT | Verified email, when available. Nullable. |
| `role` | TEXT | `requester`, `agent`, or `admin`. Defaults to `requester`. |
| `is_active` | BOOLEAN | Whether the account is active. Defaults to true. |

### `teams`

Defines support queues such as Hardware and Network.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK for the team. |
| `name` | TEXT | Unique team name. |
| `is_active` | BOOLEAN | Whether the team is active and eligible for new routing. Defaults to true. |

### `team_members`

Connects agents to teams. The two columns together form the PK, so the same agent–team pair can appear only once.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `team_id` | UUID | FK to `teams.id`. |
| `user_id` | UUID | FK to `users.id`. |

### `categories`

Stores the issue types a requester can select and determines which team receives a new ticket.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK for the category. |
| `name` | TEXT | Unique label shown in the form, such as Networking. |
| `team_id` | UUID | FK to `teams.id`. Supplies the default routing team for a new ticket. |
| `is_active` | BOOLEAN | Whether requesters can still choose the category. Defaults to true. |

### `tickets`

Stores the original request, its support queue, and the current state of the work.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK. PostgreSQL generates the ticket ID by default. |
| `requester_id` | UUID | FK to `users.id`. Identifies who submitted the ticket. |
| `assignee_id` | UUID | FK to `users.id`. Identifies the assigned agent. Nullable while unassigned. |
| `category_id` | UUID | FK to `categories.id`. Records which category the requester selected. |
| `team_id` | UUID | FK to `teams.id`. Records the ticket’s queue even if the category’s default changes later. |
| `follow_up_of_id` | UUID | Optional FK to `tickets.id` for a new ticket linked to an earlier closed ticket. |
| `request_id` | UUID | Submission ID from the form. Unique per requester, so a retry can find the original ticket. |
| `title` | TEXT | Short description shown in the list. |
| `description` | TEXT | Full report shown in ticket details. |
| `impact` | TEXT | The requester’s report of how much the issue affects their work. |
| `status` | TEXT | Current state. Defaults to `open`. The schema also allows `in_progress` and `closed`. |
| `priority` | TEXT | Staff priority. Nullable while awaiting triage. |
| `version` | INTEGER | Edit counter starting at 1. An update with an old version can be rejected. |
| `cycle_no` | INTEGER | Resolution cycle number starting at 1. Increases when a ticket is reopened. |
| `created_at` | TIMESTAMPTZ | When the ticket was created. |
| `updated_at` | TIMESTAMPTZ | When the ticket was last updated. Used to order the queue. |
| `cycle_started_at` | TIMESTAMPTZ | Start of the current resolution cycle. |
| `closed_at` | TIMESTAMPTZ | When the ticket was closed. Nullable while open or in progress. |
| `deleted_at` | TIMESTAMPTZ | Archive timestamp. Nullable for tickets in normal results. |
| `sla_started_at` | TIMESTAMPTZ | When the service-level clock started for the current cycle. Nullable until triage. |
| `due_at` | TIMESTAMPTZ | Resolution target calculated from the clock start and the current priority. Nullable until triage. |
| `original_submission` | JSONB | Snapshot of title, description, category ID, and impact at creation. Used to compare a retry against the original request. |

### `audit_log`

Records changes such as claiming a ticket and starting work. The API saves the audit entry in the same transaction as the ticket update.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK. Generated by PostgreSQL by default. |
| `actor_id` | UUID | FK to `users.id`. Who made the change. |
| `ticket_id` | UUID | FK to `tickets.id`. Which ticket changed. |
| `action` | TEXT | Event name, such as `ticket_claimed` or `ticket_started`. |
| `changed_fields` | JSONB | Structured before-and-after values. |
| `occurred_at` | TIMESTAMPTZ | When the event was recorded. |

### `resolutions`

Stores the public resolution and closure details for each completed ticket cycle. The pair `(ticket_id, cycle_no)` is unique, so reopening can start a new cycle while leaving the earlier resolution intact.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK for the resolution. Generated by PostgreSQL by default. |
| `ticket_id` | UUID | FK to `tickets.id`. Which ticket was closed. |
| `cycle_no` | INTEGER | Which resolution cycle ended. |
| `closed_by` | UUID | FK to `users.id`. Who closed the ticket. |
| `assignee_id` | UUID | Optional FK to `users.id`. The assigned agent at closure. |
| `team_id` | UUID | FK to `teams.id`. The ticket's team at closure. |
| `category_id` | UUID | FK to `categories.id`. The category at closure. |
| `cycle_started_at` | TIMESTAMPTZ | When that cycle began. |
| `due_at` | TIMESTAMPTZ | The resolution target at closure, if one was set. |
| `closed_at` | TIMESTAMPTZ | When the ticket was closed for this cycle. |
| `public_summary` | TEXT | The resolution note the requester can read. |

### Database functions and the migration tracker

- `capture_ticket_submission()` runs before inserting a ticket and saves the original submission for retry checks.
- `check_agent_ticket_transition()` checks staff updates before they save. It distinguishes claiming, starting work, closing, and priority changes and requires the version to increase by one.
- `check_ticket_cycle_change()` checks reopening and protects the cycle fields from unrelated updates.
- `check_ticket_followup()` checks that the original ticket belongs to the requester, is closed, and is past the reopening deadline.
- `set_ticket_priority_deadline()` starts the clock on first triage and recalculates the target from that same start time if the priority changes.
- Alembic maintains a separate `alembic_version` table. Its `version_num` column tracks the applied migration revision.

### Follow-up | Resolve and close verified

Jo closed **Lab network adapter** with a public resolution, and Leo opened the same ticket and read the note. The `tickets` row holds the current status, and the `resolutions` table stores the note and closure details for that cycle. The `audit_log` entry records the status change from `in_progress` to `closed`.

## December 18, 2026 | Reopening, follow-ups, and priority

### What I verified

- I reopened a closed ticket as Leo in Swagger and in the web app. It went back to **Open**, and Jo's note was still in **Resolution history**. The original ticket ID stays the same on a reopen.
- I tested the linked follow-up flow with an expired sample ticket. After the 168-hour window, the follow-up opens as a separate ticket. The original stays **Closed**, and **View original ticket** takes me back to its resolution.
- I tested priority triage after fixing the database login. The requester reports impact first, and staff use that information to choose Low, Normal, or High. The priority change records the previous and new values in `audit_log.changed_fields` as JSONB. The resolution target is 72 hours for Low, 24 hours for Normal, and 4 hours for High.

### What I learned from debugging

The owner password error came from PostgreSQL before Alembic could run the migration. The migration uses `helpdesk_owner`, while FastAPI connects as `helpdesk_app`. It helps to check the failing login directly in `psql` before troubleshooting the web app.

### Code reading map

| What I want to understand | Where to look |
|---|---|
| Tables, keys, and indexes | [Initial schema migration](api/migrations/versions/0001_ticket_schema.py). Start with `upgrade()`. |
| Why Maya and Leo see different rows | [Ticket read policies](api/migrations/versions/0002_ticket_read_rls.py). Find `ticket_read`. |
| What the browser sends when I save a priority | [Ticket details](web/app/ticket-details.tsx). Find `updateTicket`, then follow [the Next.js proxy](web/app/api/local/proxy.ts). |
| How the backend checks who can edit and prevents stale writes | [Ticket API](api/app/tickets.py). Find `update_ticket_priority`, `change_ticket_priority`, and `set_ticket_identity`. |
| How PostgreSQL calculates the resolution target | [Priority migration](api/migrations/versions/0011_ticket_priority.py). Find `staff_set_priority` and `set_ticket_priority_deadline()`. |

From the `api` directory, `.venv/bin/python -m alembic upgrade head --sql | less` prints the planned SQL without changing the database. In a live `psql` session, `\d+ public.tickets` shows the current table definition.

### Overdue tickets | Live test verified

I turned on **Overdue only** as Jo and saw **Projector won’t turn on** in the Hardware queue. The ticket showed both **Open** and **Overdue**. Open tells me where the ticket is in the workflow, and Overdue tells me it has reached its resolution deadline. I switched to Leo with the same filter and confirmed the projector ticket was absent because it belongs to Maya.

The API calculates overdue status from the existing `due_at` column, so we did not need a migration. A ticket qualifies if it is Open or In progress, has a deadline at or before the database clock, and is still in the normal queue. [The ticket API](api/app/tickets.py) uses the same overdue condition for the badge, the filtered list, and its pagination count. PostgreSQL’s row-level security still limits which tickets each account can see.

When the page stopped working, both local servers had stopped. I learned to check the Next.js page on port 3000 and FastAPI’s `/ready` endpoint on port 8001 separately. After restarting FastAPI, I used the new Jo token from that run.

### Deadline reminders and admin escalation

- I tested the manual reminder check as Jo. It looks at assigned Open or In progress tickets from the point when 75% of the resolution window has passed until just before the deadline. The ticket ID and cycle number form a composite key that prevents a second reminder for the same cycle.
- The [deadline worker](api/app/reminder_worker.py) checks every 60 seconds while running. Jo’s reminder panel refreshes every 30 seconds. The worker and manual check share the same reminder table. An isolated PostgreSQL check created one reminder, skipped a closed sample, and created zero duplicates when run again.
- At or after the deadline, the worker records an escalation for an overdue ticket, including unassigned tickets. I verified that **Projector escalation test** appeared in Ari’s **Overdue escalations** panel. The older projector ticket was already closed, so rerunning its original seed left it closed. A separate fixture gave me a new overdue ticket without editing the old one.
- Closing a ticket removes it from the active escalation queue. PostgreSQL keeps the escalation record. A reopened ticket starts a new cycle, which can earn its own reminder and escalation.

### New database tables

| Table | Columns and purpose |
|---|---|
| [`deadline_reminders`](api/migrations/versions/0012_deadline_reminders.py) | `ticket_id` links to the ticket, `cycle_no` identifies its resolution cycle, `recipient_id` links to the assigned agent, `due_at` captures the deadline at delivery, and `created_at` records when the reminder was made. |
| [`deadline_escalations`](api/migrations/versions/0014_deadline_escalations.py) | `ticket_id` and `cycle_no` identify the escalated cycle, `due_at` preserves the missed deadline, and `created_at` records when the worker escalated it. Admins can read the escalation queue. |

Both tables use `(ticket_id, cycle_no)` as the primary key. I can trace the scheduled work through `run_scheduled_deadline_reminders()` in [migration 0013](api/migrations/versions/0013_scheduled_reminders.py) and `run_scheduled_deadline_escalations()` in migration 0014.

### Debugging notes

The reminder endpoint could be deployed while its PostgreSQL table was still missing. The error improved once the app named the missing migration. Applying migration 0012 fixed the live manual check. An empty admin escalation queue can also be valid. The ticket must still be working, have reached its deadline, and have been picked up by the worker.

### Next checkpoint

When I return, expand ticket history to show who resolved a ticket and who reopened it. Those actions already have an actor and timestamp in the audit log. The current public history shows the resolution note and closure time.

## December 20, 2026 | Following API requests and building public ticket history

### JSON and request retries

- A canonical format gives equivalent data one agreed-upon representation. Regular JSON allows different key order and spacing. A canonical JSON format needs additional rules about how to write the data.
- HelpDesk Lite compares the parsed submission fields against the original values stored in PostgreSQL's `JSONB`. Sending the same fields in a different order still counts as the same submission. Changing the title while reusing the same request ID causes a conflict.
- JSON is the format we use for the API body. YAML, TOML, and INI are common choices for configuration, XML can represent nested data, and CSV is useful for flat exports. Our `alembic.ini` configures database migrations.

### Where the New Ticket request goes

| Step | What happens | Where to look |
|---|---|---|
| Browser | The form sends `POST /api/local/tickets` with the submission JSON and local bearer token. | [New Ticket form](web/app/new-ticket-form.tsx) |
| Next.js | The exported `POST` handler passes the request to the proxy. The proxy calls FastAPI at `http://127.0.0.1:8001/api/v1/tickets`. | [Route handler](web/app/api/local/tickets/route.ts) and [proxy](web/app/api/local/proxy.ts) |
| FastAPI and PostgreSQL | The router prefix and `@router.post("")` make up the URL. `submit_ticket()` handles the request, and `create_ticket()` handles routing and saving or finding a retry. | [Ticket API](api/app/tickets.py) |

When a function has a generic name like `submit()`, I can follow the HTTP method and URL to find which API it calls. The browser's Network tab shows the call to Next.js. The FastAPI terminal shows the server-to-server call.

### What I verified in Postman

I tried the local API with Maya's and Ari's bearer tokens. On `GET /api/v1/deadline-escalations`, Ari received `200 OK` and Maya received `403 Forbidden`. That shows FastAPI enforces the admin rule when requests come directly from Postman, even without using the web app.

### Public resolution history

[Migration 0015](api/migrations/versions/0015_public_ticket_history.py) adds `ticket_history_events`. Each row has an event `id`, the `ticket_id`, a `kind` of `resolved` or `reopened`, the `actor_name`, the `occurred_at` timestamp, and a `resolution_id` for a resolution event. The public note still comes from `resolutions`.

The migration fills in earlier events using the account names available at migration time. For new events, `publish_ticket_history()` copies the display name when the resolution or reopening is recorded. Ticket row-level security controls who can see these entries. The raw audit log stays private.

The isolated PostgreSQL test verified the backfill, new events, and ticket access rules. The API tests and Next.js build passed. I completed the Postman check for public ticket history.

## December 20, 2026 | Admin ticket audit history

I added a per-ticket **Audit history** panel for Ari. The panel shows the person, time, and recorded field changes for actions such as claiming a ticket, starting work, resolving or reopening it, and changing priority. **Resolution history** still shows the public actions and notes to people who can read the ticket.

| What I want to understand | Where to look |
|---|---|
| How PostgreSQL remembers who acted | [Migration 0016](api/migrations/versions/0016_admin_ticket_audit.py) adds `audit_log.actor_name`. Its trigger saves the display name during new inserts. Earlier entries are filled in with the names available during the migration. |
| Where access is checked | [The audit endpoint](api/app/ticket_audit.py) checks the caller's role, and the migration's read policy checks the active admin account and ticket visibility before returning rows. |
| How audit events reach the page | [The audit panel](web/app/ticket-audit.tsx) requests `GET /api/local/tickets/{id}/audit`. [The route handler](web/app/api/local/tickets/[id]/audit/route.ts) forwards it to FastAPI. |

I finished the local audit check after restarting FastAPI. The isolated PostgreSQL check also verified actor-name capture, the backfill for older entries, and admin-only access.

### How to reproduce the audit check

Apply migration 0016 and restart FastAPI. Open **Lab network adapter** as Ari and check **Audit history**. In Postman, confirm Ari receives 200 from `GET /api/v1/tickets/{id}/audit` and Leo receives 403. Open the ticket normally as Leo to confirm his public **Resolution history** is still visible. The [API README](api/README.md#test-admin-ticket-audit-history) has the full request URL.

## December 20, 2026 | Ticket search and Excel export

### Ticket search

I tested search in the browser with Maya and Leo. Searching for `printer` as Maya found her printer ticket. Leo's adapter ticket ID returned zero tickets for Maya and found the adapter when I searched as Leo. Searching the entire queue still means searching the rows that my account is allowed to read.

- React stores the text I'm typing in `searchDraft`. Submitting the search applies the term and returns the queue to page one. The applied term travels as `q` along with the status and overdue filters.
- Next.js forwards `GET /api/local/tickets` to FastAPI's `GET /api/v1/tickets`. FastAPI validates the query parameters and sets the transaction's user ID and role from the authenticated account. The browser Network tab shows the Next.js request, and Swagger or Postman can call FastAPI directly.
- PostgreSQL looks up a complete UUID by exact ID. For text, `strpos(lower(...), lower(:search_text))` finds literal, case-insensitive matches in the title or description. The search term is a bound SQL value. The count and page use the same filters and read-only, repeatable-read transaction, so the total reflects the same visible matches as the rows.
- The current search uses ordinary substring matching. Exact ID lookups can use the existing primary-key index. Search required no schema migration.

### What each frontend tool does

| Tool | What I used it for |
|---|---|
| React | Components and state for draft versus applied search, filters, pagination, loading, and errors. |
| Next.js | File-based routes and the server-side proxy that sends the browser request to FastAPI. |
| KendoReact | The optional grid that renders the ticket rows. The standard table view uses the same API results. |

### Excel export

I verified the live **Export to Excel** download after restarting FastAPI. The browser calls `GET /api/local/tickets/export.xlsx`, and Next.js forwards the XLSX response from FastAPI. The export uses the same search, status, overdue filter, row-level security, and sort order as the queue. It includes matches across all pages. A search with zero matches produces a workbook with column headings. The limit is 50,000 rows, and the API asks me to narrow the filters if I go over it.

XlsxWriter writes the ticket titles as text, so a title such as `=1+1` stays exactly that in Excel. Dates are written as Excel dates labeled UTC. The workbook includes the ticket ID, title, impact, status, priority, team ID, updated time, due time, and overdue flag.

The isolated PostgreSQL check gave Maya and Leo separate exports and matched Ari's 32 export rows to both queue pages in the same order. Automated tests checked binary download headers, literal formula-like text, and the row limit. The full suite passed 52 API tests, and the Next.js build passed.

### Code reading map

| What I want to trace | Where to look |
|---|---|
| How the browser submits the search or starts a download | [Ticket queue](web/app/tickets-client.tsx). Find `ticketFilters()`, `changeSearch()`, and `exportTickets()`. |
| How local requests reach FastAPI | [Next.js proxy](web/app/api/local/proxy.ts). Compare the ticket-list and workbook responses. |
| Where search and export share their database filters | [Ticket API](api/app/tickets.py). Find `ticket_list_filters()`, `read_ticket_page()`, and `export_tickets()`. |
| How rows become Excel cells | [Workbook writer](api/app/ticket_workbook.py). Find `write_ticket_workbook()`. |
| How to repeat the live checks | [API test instructions](api/README.md#test-ticket-search). |

### Next checkpoint

Decide which additional queue filters to build next. Reuse each filter in the Excel endpoint and compare the workbook rows with the same filtered queue.

## December 21, 2026 | Project documentation and live search (implementation checkpoint)

- Replaced the outdated primary README with a progress summary, all 18 original user stories, their current acceptance status, and a phase-based roadmap through the first web release and later extensions.
- Added [DATABASE_REFERENCE.md](DATABASE_REFERENCE.md) with the 10 implemented application tables, the Alembic tracker, every column and its PostgreSQL type, and database functions. Added [API_REFERENCE.md](API_REFERENCE.md) with the implemented endpoints, handlers, access, parameters, response shapes and useful helpers.
- Search now applies automatically after a 250 ms typing pause (debouncing). Editing or deleting a character triggers the same process. Emptying the field applies an empty query immediately, retaining any selected filters. Clear filters removes the chips independently. Enter still applies the term immediately.
- Status, Priority and Overdue appear as selectable search chips. Priority uses the existing column; Awaiting triage is `priority IS NULL`, whereas concrete priority values are bound parameters. All three chips combine with search and use the same query builder for the list and XLSX. Changing the search/filter returns to page one. The export and pagination controls are disabled while a new search term is pending.
- No migration is necessary. The API test suite passed 59 tests (including new priority cases), TypeScript and the Next.js production build passed, and Alembic reports one head at 0016. The isolated PostgreSQL rerun was blocked by the environment's shared memory restriction; live browser/Excel acceptance has not been performed yet.

### Manual acceptance checklist

1. Restart the local API and web server. Use fresh tokens. As Maya, type `printer` slowly, backspace one letter at a time, then delete the last character. Confirm that the grid updates without a Search click and returns to the unsearched queue when empty.
2. As Ari, choose Status: Open and Priority: Awaiting triage. Search for a known untriaged ticket. Confirm both selected chips are highlighted and the filtered count matches the rows. Clear the text (chips persist), then Clear filters to remove the chips. Toggle Overdue only.
3. Export the filtered queue and compare IDs/order against every matching page. Switch to Maya and verify Leo's ticket ID returns zero rows and an empty workbook with headings.
4. In Swagger, test GET /api/v1/tickets with priority=awaiting_triage and priority=high. An invalid priority such as urgent returns 422. No live test results should be recorded as passed until observed.

### Next checkpoint

After browser and Excel acceptance, add search chips for team, category, people and dates. Decide whether the date refers to creation or last update, then add stable allowlisted sorting and URL persistence.


### Live acceptance confirmed

I tested typing, backspacing, empty search, combining and clearing chips, exporting the filtered queue, role isolation and the new Swagger priority values. All manual checks worked. The previous checkpoint is accepted.

## December 21, 2026 | Team filter

Added a **Team** search chip that filters by the ticket's routing team, not by membership. The API returns team options derived from the entire caller-visible ticket queue, rather than from the current page or directory. It deliberately includes historical inactive teams if an authorized ticket still uses them. A directly assigned cross-team ticket can therefore contribute a team label to an agent's options.

- [Migration 0017](api/migrations/versions/0017_team_filter_labels.py) grants SELECT on the existing `teams.name` column only. No new table or column.
- `GET /api/v1/tickets/filter-options` in [tickets.py](api/app/tickets.py) applies transaction-local identity before selecting distinct team labels from RLS-visible tickets.
- `team_id` is a UUID query parameter on both the ticket list and XLSX endpoint. `ticket_list_filters()` binds it alongside other filters; malformed IDs return 422 and inaccessible team IDs produce zero matching rows.
- The web client loads scoped team choices on sign-in and Refresh, clears them when switching accounts, and uses the shared query builder for grid and Excel.

### Manual acceptance (pending)

Apply migration 0017 as the database owner, restart FastAPI, restart or refresh the web app, and sign in with a fresh Ari token. Choose Hardware and Network separately, combine with priority and search, compare workbook and grid IDs, then clear filters. As Leo, check that an inaccessible team or ticket never yields unauthorized results. If Jo has a Network ticket directly assigned to her, verify that Network is present even though her membership is Hardware. In Swagger, verify filter-options returns only teams represented by authorized tickets and an invalid team_id returns 422.

### Automated verification

66 API tests passed, including team option authentication, request-identity setup, empty options, bound count/page/export predicates and malformed UUID rejection. TypeScript and Next.js production build passed. Alembic reports a single head at 0017; offline upgrade SQL contains the intended column-only grant. The new live migration, browser and actual database RLS acceptance remain for the manual test. The API reference matches all 19 OpenAPI operations.

### Team filter live acceptance confirmed

The initial dropdown had no team choices. Swagger returned "Team labels are unavailable. Check migration 0017." The API's handling of PostgreSQL insufficient privilege exposed the missing permission. Alembic initially failed with "no password supplied"; I supplied the owner password privately using a temporary environment variable, applied migration 0017, verified the revision and cleared the password variable. I confirmed all team dropdown, combined filter, Excel and account-scope checks worked.

### Search result display refinements

- Renamed the empty Team selection to **All teams** so its reset behavior is clear: it removes the team condition, rather than adding a separate team. Used **All statuses** and **All priorities** for consistency.
- Added the matching ticket count directly below the filter toolbar. The bottom count now shows the visible page range and total (for example, Showing 1–25 of 32 tickets). Both use the API total, not the number of tickets on the current page. While search results are updating, the top count is hidden and the bottom displays an updating message to avoid mislabeling stale counts.
- No backend or schema changes were necessary for these refinements. TypeScript, Next.js production build and all 66 API tests passed. Manual acceptance of the revised labels and count display is still pending.

Next feature: Category filtering.

### Result count refinements accepted

I confirmed the renamed reset options and ticket counts above and below the grid worked in the browser.

## December 21, 2026 | Category filter

- Added an **All categories** chip alongside Team. The existing filter-options response now includes a categories array sourced from the caller's full RLS-visible queue, including inactive historical categories if a visible ticket references one. Team and category choices remain independent of the applied search, filters and page.
- Extended `ticket_list_filters()` with a bound `category_id` UUID. The list count, page rows and XLSX export share this predicate. A malformed category UUID returns 422; a category with no authorized matches returns an empty result. Team and category combine with AND.
- The new filter state resets on account switch, successful new ticket and Clear filters. Search result counts and pagination reflect the filtered total.
- No migration required; migration 0005 already grants the existing category label permission, alongside the earlier category ID grant. The migration head remains 0017.

### Manual acceptance (pending)

Restart FastAPI and sign in with a fresh Ari token. Choose Hardware and Networking categories separately, compare the grid and Excel IDs and count, combine Category and Team (a nonmatching combination should return zero), then clear Category and all filters. Switch to Maya or Leo and verify the options reflect only categories from their visible tickets. In Swagger, confirm GET /api/v1/tickets/filter-options returns both teams and categories and GET /api/v1/tickets accepts category_id. The next checkpoint is people filtering.

### Automated verification

69 API tests passed, including category UUID filtering, option scope query structure, count/page/export parity and malformed category UUID validation. TypeScript and the Next.js production build passed. Live PostgreSQL and browser acceptance have not yet been repeated for Category.


### Category acceptance confirmed

I tested category selection, combined filters, filtered counts, Excel export, resetting and account scope. All checks worked.

## December 21, 2026 | People filtering

- Added separate **All requesters** and **All assignees** chips. A requester is the original submitter of a ticket; an assignee is the support agent currently responsible for it. **Unassigned** matches SQL NULL rather than a user ID.
- The shared filter-options endpoint now returns teams, categories, requesters and assignees, independent of the current search, filters or page. It contains display names only for users participating in visible tickets, without exposing email, tenant identity or a general user directory.
- [Migration 0018](api/migrations/versions/0018_ticket_people_filters.py) adds a no-argument `list_ticket_people_options()` security-definer function. It checks the account's actual active role, uses owner-only function-scoped RLS policies and explicitly checks ticket ownership/team membership/direct assignment. Transaction-local scan flags are saved and restored on exit, and unrelated worker scan flags are disabled during lookup. The existing users lookup policy remains unchanged; there is no direct grant of display-name access.
- The `requester_id` and `assignee_id` predicates use bound UUIDs and are shared by count, page and export. A malformed filter returns 422. The frontend resets both selections on Clear filters, new ticket or account switch and clears participant options when switching accounts.
- Added a read-only PostgreSQL integration check at [tests/rls/people_filters.sql](tests/rls/people_filters.sql) comparing participant IDs with actual ticket RLS for all four fictional accounts, including missing and mismatched identity checks. It is intended for the local seeded database as helpdesk_app after migration.

### Automated verification

79 API tests passed, including bound people predicates, unassigned filtering, invalid UUID rejection and export parity. Alembic reports one head at 0018 and offline upgrade SQL generated successfully. Live PostgreSQL migration, integration check and browser acceptance remain pending.

TypeScript validation and Next.js production build also passed.


### Migration 0018 troubleshooting

The initial live upgrade failed because PostgreSQL rejected CREATE FUNCTION SET on the custom app.people_filter_scan parameter. Migration 0018 now uses runtime set_config calls with saved/restored scan values, matching the existing scheduled workers. No elevated privileges or broader user access were granted. The failed transactional upgrade must be retried and the revised read-only RLS check must pass before recording live acceptance.


### Dependency manifests

Added `api/requirements.txt` with pinned runtime and migration dependencies, constrained by the existing development lock so packages stay aligned. The full development lock includes pytest and HTTPX. The frontend already has `web/package.json` and `web/pnpm-lock.yaml`, the JavaScript equivalents of a requirements file and dependency lock. Updated the setup documentation for both components; no dependency upgrades were made.


### People filtering live acceptance confirmed

After correcting migration 0018, I reapplied it using the database owner credentials and completed the migration verification, read-only people-filter RLS script, and API restart. I then confirmed that the Requester and Assignee chips, Unassigned, combined filters, ticket counts, Excel exports, Clear filters, and account-specific options worked in the browser. This is student-reported live acceptance; the automated test result and SQL migration generation are recorded separately.

### Next checkpoint

Implement date range filtering, decide which ticket date field(s) to expose and make date boundaries consistent for the queue and Excel. Then add sorting and URL persistence. Category and People filters and both dependency manifests are ready to commit.


## December 22, 2026 | Updated-date range filtering

- Added optional `updated_from` and `updated_to` ISO calendar-date parameters to the ticket list and XLSX export APIs. The range targets `tickets.updated_at`, not creation or due dates.
- The shared filter builder binds timezone-aware UTC datetimes: start is inclusive (`>=` at midnight) and end is exclusive (`<` the next midnight). This includes the entire selected final day without rounding away fractional seconds. Either boundary can be omitted.
- Invalid calendar dates, non-date timestamps, reversed ranges and an end date beyond the representable next midnight return HTTP 422. SQL compares the existing timestamp column directly; there is no schema change or migration, and RLS still controls which rows are visible.
- Extended the local Next.js proxy allowlist and shared query builder. The Date range chip opens a keyboard-accessible native date form. Applying a range resets pagination; Clear dates removes only date bounds; Clear filters, account switches and new ticket submission reset them. The grid now labels and displays Updated in UTC to match the Excel workbook.
- Automated verification: 98 backend tests passed, including date validation, open-ended ranges, same-day and leap-day boundaries, and count/list/export predicate parity with combined filters. TypeScript and the Next.js production build passed.
- Live acceptance pending: restart FastAPI and Next.js, sign in as Ari, compare same-day and open-ended ranges with visible Updated (UTC) values, combine with status/team/people and search, verify Excel IDs and count, test reversed dates and reset, then switch to Maya or Leo to verify scope. No new migration required. Next after acceptance: sorting followed by URL persistence.

### Date range live acceptance confirmed

The student confirmed the browser testing checklist passed on December 22, 2026. Updated-date filtering is accepted, including combined filters, date validation, Excel parity and role scope. Next checkpoint: server-side sorting and then URL persistence.


## December 22, 2026 | Server-side ticket sorting

- Added the `sort` query parameter to the ticket list and XLSX export endpoints. Eight allowlisted choices cover both directions for updated time, title, priority and status. The default remains newest update first.
- SQL uses server-owned ORDER BY expressions rather than interpolating arbitrary user input. Title order is case-insensitive. CASE expressions rank priority by low, normal, high and status by open, in progress, closed. Awaiting triage (NULL priority) always sorts last in either direction. A descending ticket ID breaks ties consistently for pagination.
- Sorting runs in the database before LIMIT/OFFSET, so all matching authorized records are sorted, not just the visible page. The total count is unchanged and the Excel export uses the same ordering without pagination. Existing RLS policies and schema are unchanged.
- Added a Sort by dropdown shared by the plain table and Kendo grid. Changing sort resets page one and retains the active search and filters; refreshing and paging retain the chosen sort. Clear filters does not reset sort. Switching accounts or reconnecting restores the default. The shared Next.js proxy and query builder include sort.
- Automated verification: 115 backend tests passed, including all sort values, invalid input rejection, default order, count/list/export parity, and in-memory SQL fixture checks for rank, ties, null ordering and page boundaries. TypeScript passed. Live PostgreSQL/browser acceptance remains separate.
- Manual acceptance: restart API, open the queue as Ari, exercise both directions for each field, check counts and filter combinations, compare sorted IDs across pages and Excel, verify default sort after switching accounts. Next checkpoint: URL-based search, filter and sort persistence (no credentials in URL).


## December 22, 2026 | URL-based queue persistence

- Added a shared `web/app/ticket-query.ts` parser and serializer for browser and API query parameters. Applied search text, all filter values, sort and page can be restored from a copied or refreshed link.
- The browser uses `history.replaceState` to avoid adding history entries for every keystroke. Defaults are omitted. URL input is validated against status/priority/sort allowlists, UUID shapes, date ranges and pagination limits. Invalid values are ignored and stale page numbers are clamped from the authorized total count.
- Login tokens remain in memory and are never serialized. Reloading or opening a copied link requires sign-in; RLS independently scopes the results and filter labels to the authenticated user. Search text and filter IDs themselves are visible in links, so confidential search text should not be shared. Account switching clears the queue URL and state.
- Search, filter and sort changes reset page one; Clear search and Clear filters remove only their corresponding parameters. The list and Excel continue to use the same filter/sort serialization, except export does not receive a page.
- Automated verification: six dependency-free Node tests for URL round trips, special characters, safe defaults, malformed values, date/UUID parsing and page handling; 115 backend tests and TypeScript passed. Live browser acceptance for sorting and URL persistence is still pending explicit confirmation.
- Manual acceptance: use combined search and chip selections, copy the URL, refresh and sign in again, verify values/count/order and Excel, check pagination and clearing, test a copied link as a different account, and ensure no token ever appears in the address bar. After acceptance, move into collaboration and evidence (public replies, staff-only notes and attachments), tracking remaining search/navigation acceptance criteria separately.


### Phase 4 acceptance and closeout (December 22, 2026)

The student confirmed that the final browser test checklist passed, including the saved URL, restored search/filters/sort after sign-in, clear/reset, pagination and account switching. Automated sorting coverage is recorded above; this is student-reported live acceptance, not an automated end-to-end browser run. The 11 planned queue search capabilities are implemented and accepted for local development.

Final regression check: 115 API tests passed, all six Node URL tests passed, TypeScript passed, and Alembic still has the single head `0018_ticket_people_filters`. Date filtering, sorting and URL persistence did not require any new database tables or migrations. The API and database references and primary README now reflect this checkpoint.

Phase 5 will begin with public ticket comments/replies. Then implement staff-only notes with explicit authorization at both API and database boundaries, and attachments using private storage with file validation and authorized downloads. Private-note exclusion from search, Excel and notifications and cross-account isolation remain acceptance checks for the next phase. Wider application navigation, production sign-in, deployment, CI and remaining roadmap stories are still pending.


## December 22, 2026 | Phase 5: public ticket replies

- Added migration 0019 with the ticket_comments table, author snapshot, public body and retry key. RLS restricts reads to authenticated accounts with parent ticket access. The restricted app role has no direct mutation privileges; an owner-controlled function rechecks actual role and scope, locks the parent against concurrent state changes, rejects new replies on closed tickets and handles identical retries. Replies do not bump ticket version or change SLA/update time.
- Added GET and POST comments routes, paginated newest-first public replies, server-generated identity and timestamps, and plain-text ticket-detail composer with retry protection. Staff-only notes and attachments remain separate work.
- Updated the living requirements with accepted queue behavior and public-reply requirements; updated README, API and database references. Automated verification: 134 API tests, TypeScript and offline Alembic SQL generation passed. A disposable PostgreSQL cluster could not initialize because the sandbox denied shared memory; the existing local server requires owner/app credentials. Apply migration 0019 locally and run tests/rls/public_comments.sql (rollback-only fixtures) before recording live acceptance.


### Public replies live acceptance confirmed (December 22, 2026)

The student confirmed migration 0019 was applied, the rollback-only PostgreSQL security test completed with its success notice and ROLLBACK without errors, and all eight browser acceptance checks passed. This included authorized Maya/Jo/Ari replies, Leo's denied access, server-generated reply attribution, persistence after refresh, blank-input rejection and closed-ticket read-only behavior. The direct SQL lab verified reply retry semantics, role scope, forged/missing identity denial and restricted table privileges; fixtures were rolled back. This is student-reported live acceptance, separate from the automated API and TypeScript tests. Next: staff-only internal notes, with separate read/write authorization and explicit non-disclosure in requester outputs, search, Excel and notifications.


## December 22, 2026 | Staff-only internal notes

- Migration 0020 creates ticket_internal_notes as a separate append-only table. Keeping public replies and internal notes in separate tables reduces accidental cross-visibility. The read policy independently verifies active staff identity and parent scope; the writer rechecks both and reuses the transaction-local parent lock from migration 0019. No direct table mutation grants. Request keys, metadata and closed-ticket behavior match public replies.
- Added separate GET/POST internal-notes endpoints; requester access fails with 403 before database access, scoped staff receive 404 for hidden parents. Successful responses use no-store. Shared composer has an unmistakably labeled amber staff-only panel, separate draft and endpoint. Requester views do not mount the internal component.
- Internal note content is not copied into ticket details, public replies, queue search, XLSX, audit payloads or notifications. Existing lifecycle version/status/SLA remain unchanged.
- Automated verification: 156 API tests passed, including requester denial, endpoint separation, pagination, retry/error behavior and query/schema non-disclosure checks; six frontend URL tests and TypeScript passed; offline Alembic generation succeeded. Live migration and rollback-only PostgreSQL security lab tests/rls/internal_notes.sql remain pending, followed by browser and Swagger acceptance. Updated requirements, README, database and API references.


### Internal notes troubleshooting and live acceptance (December 22, 2026)

Initially, Jo and Ari could see the internal notes panel but not the composer because the running FastAPI process had not loaded the new endpoints. After restarting, the composer appeared but Add internal note was disabled and the API reported that migration 0020 was required. Applying the migration and refreshing the notes resolved the problem. This demonstrates the distinction between frontend code, the running API version and the live database schema.

The student subsequently confirmed the rollback-only SQL lab and eight browser/Swagger acceptance checks were successful. This included authorized staff note posting, requester non-disclosure, requester GET/POST denial, search and workbook exclusion, closed-ticket read-only behavior and persistence. These are student-reported live checks, separate from the automated tests. Next: ticket attachments, private Azure Blob storage, validation and access-controlled download.

## December 22, 2026 | Ticket evidence implementation (pending live acceptance)

- Created migration 0021: ticket_attachments metadata with uploader snapshot, original filename, MIME allowlist, BIGINT byte length, SHA-256, server timestamp and per-ticket/uploader retry key. RLS and a scoped owner-controlled function follow the established ticket parent pattern.
- Added paged GET, bounded binary POST and authorized binary download endpoints, a private local-development object store and an Attachments section. Downloads recheck identity, parent scope and byte integrity. Existing ticket version/status, queue search and exports are unchanged.
- Used API-mediated local storage instead of direct Azure upload for this learning slice. No actual user files yet; cloud storage, quarantine, malware scanning, quotas and orphan cleanup are pending. Documented the decision in ADR 0003.
- Automated verification: 180 backend tests, six existing Node tests, TypeScript and offline migration SQL generation passed; the isolated live PostgreSQL lab could not initialize because sandbox shared memory is denied. Apply migration 0021 to the real local development database and run tests/rls/attachments.sql before browser testing.


### Ticket evidence live acceptance and Phase 5 closeout (December 22, 2026)

The student confirmed migration 0021 was applied and all eight final acceptance checks passed: PNG/JPEG/PDF uploads; persistence and download after refresh; invalid and oversized file rejection; authorized Jo/Ari access; Leo's denial including Swagger; closed-ticket download-only behavior; filename exclusion from queue search and Excel; and successful rollback-only PostgreSQL security test. These are student-reported live results, not independently rerun browser or database checks by the assistant.

Phase 5 is complete for the local development scope. The evidence store remains a synthetic-data-only local implementation. Real-world release requires private Azure Blob storage, quarantine, malware scanning, rate/size quotas, privacy-safe logging and orphan cleanup. The next planned phase is production identity and administration, with admin assignment/reassignment proposed as the first local workflow before external identity configuration.

## December 22, 2026 | Phase 6: admin ticket assignment (implementation; live acceptance pending)

- Started `feature/admin-ticket-assignment` after the Phase 5 closeout. Added fictional Kim to the Network team to test cross-team access without altering existing ticket fixtures.
- Migration 0022 adds two security-definer functions and owner-only parent/audit policies without changing the 13-table schema or expanding direct app-role user reads. The write locks the authorized working ticket, validates its version and active agent, updates the existing assignee/version/timestamp and records the old/new agent in the audit log atomically. No change to routing, status, priority, SLA or cycle.
- Added admin-only GET assignment-agents and POST assign endpoints, local proxy routes, admin assignment column and ticket detail chooser, and readable assignment audit labels. Same-agent assignments at the current version are no-ops.
- Automated verification: 202 backend tests, six frontend URL tests, TypeScript and offline migration SQL generation passed. Added rollback-only `tests/rls/admin_assignment.sql`; the local owner must apply 0022 and seed Kim, then run the lab with restricted app credentials and complete browser acceptance before marking the story complete. The isolated PostgreSQL cluster could not initialize in the sandbox (shared memory denied).
- Learning point: assigning a ticket is distinct from moving the routed team or starting work. Direct assignment adds access without granting broad team membership. Existing reminders stay historical; assignment notifications and broader admin management are separate work.

### Phase 6.1 closeout and pause (December 22, 2026)

The student confirmed testing is done after the migration 0022, Kim seed, restricted-role rollback lab and browser acceptance instructions. This is student-reported local acceptance, not a fresh independent run of their live database or browser. The previous automated baseline was 202 API tests, six frontend URL tests, TypeScript and offline migration SQL generation. Story 15 is complete for local development. Admin assignment/reassignment is accepted; Phase 6 overall remains in progress.

The project is taking a planned break here. On return, check Git status and migration head before making changes. Resume with admin account management, active/deactivated account rules, role changes and last-active-admin protection; then team memberships and category management, Entra sign-in, archive/restore and operational counts. Keep existing ticket scope, versioning and audit guarantees. Review the README roadmap and API/database references first. Do not use real campus accounts or evidence in the local sandbox.

## Phase 6.2 | Admin account management (implementation and acceptance)

- Started `feature/admin-account-management` from synchronized checkpoint `6b10d44`. Built the account directory for admins, literal name search/pagination, explicit review/confirmation of role and active-status changes, and per-account audit history.
- Migration 0023 adds `users.account_version` and `account_audit_log` (14 application tables total), preserving identity data and all existing tickets/memberships. A database function serializes changes with a transaction advisory lock and locks active admins and the target account. It verifies the real active admin, checks target version, refuses removal of the last active admin, and appends only actual changes to audit in the same transaction. No unscoped application-role directory SELECT or UPDATE is granted.
- Added GET `/api/v1/admin/accounts`, PATCH account, GET per-account audit, and local Next proxy routes. Local tokens now identify a fixed seeded account, not a fixed role; each request reloads the current role and active flag. Production Entra provisioning remains planned.
- Existing assignments and memberships are deliberately retained, so admins must reassign unfinished tickets when an agent loses access. No automatic reassignment or account deletion.
- Verification: 231 backend tests, six frontend URL tests, TypeScript, and offline migration SQL generation passed. Local migration and rollback-only account access lab (`tests/rls/admin_accounts.sql`) and browser acceptance remain pending. The sandbox denied PostgreSQL shared-memory allocation during isolated initdb, so live database validation must be performed on the actual local development database.

### Phase 6.2 closeout (December 22, 2026)

The student confirmed testing was done after the migration 0023, rollback-only SQL lab and browser checklist instructions. This is student-reported local acceptance, not an independently repeated live database or browser run. The implementation baseline is 231 API tests, six frontend URL tests, TypeScript and offline migration SQL generation. Account management is accepted for local development; story 11 and Phase 6 overall remain in progress.

Next: Phase 6.3 admin team and membership management, with scoped authorization and audit, followed by category management. Keep account access versioning, last-admin protection and historical ticket assignments intact. Entra provisioning, production identity and the remaining roadmap are still planned.

## Phase 6.3 | Admin team and membership management (implementation and acceptance)

- Started `feature/admin-team-management` from synchronized checkpoint `d8e7040`. Ari now has a separate Manage teams directory with creation, rename, active/inactive status, roster and audited membership changes.
- Migration 0024 adds `teams.team_version`, case-insensitive trimmed team name uniqueness, owner-only membership write policy and `team_audit_log` (15 application tables). Checked security-definer functions use the same authorization and advisory lock as account changes. Real metadata/roster edits advance one shared team version and append an audit atomically.
- Team membership controls team-based ticket access. Removing membership does not remove direct assignments or rewrite ticket routing. Only active agents can be added to an active team; dormant memberships remain visible to admins for removal. Deactivation requires no active category routes and does not revoke existing ticket access.
- Six admin team API operations plus local proxy routes. Reused the active assignment-agent directory rather than exposing all account identity fields. Added strict validation and confirmation for changes.
- Verification: 261 API pytest tests, six frontend URL tests, TypeScript and offline migration SQL generation passed. Isolated PostgreSQL initdb could not allocate shared memory in the sandbox; migration 0024, rollback SQL lab and browser acceptance still need to be completed locally. Category administration is next after acceptance and Git closeout.

### Phase 6.3 closeout (December 23, 2026)

The student confirmed migration 0024, rollback-only SQL lab and Manage teams browser acceptance all passed. Final automated rerun: 261 API tests, six frontend URL tests, TypeScript and offline migration SQL generation passed. Live acceptance is student-reported. Next: versioned category administration and routing changes for future submissions, without rewriting existing ticket routing.

## Phase 6.4 | Admin category management (implementation; acceptance pending)

- Created `feature/admin-category-management` from synchronized checkpoint `412bd07` after student-confirmed Phase 6.3 acceptance and merges #20 and #21.
- Migration 0025 adds `categories.category_version`, case-insensitive category-name uniqueness, and `category_audit_log` (16 application tables). Four checked security-definer functions provide the directory, active team options, atomic versioned updates and audit; all writes share the existing account/team advisory lock.
- Added five admin API operations, local proxies and Manage categories screen. Create, rename, reroute, deactivate/reactivate, search and inspect audit. Historical routing on tickets stays intact; existing category labels reflect the current name. Active categories require active destination teams.
- Verification: 290 API tests, six frontend URL tests, TypeScript and offline migration SQL generation. Isolated PostgreSQL initdb failed because the sandbox denied shared memory allocation; live migration, rollback lab and browser acceptance still pending.

### Phase 6.4 closeout (December 23, 2026)

The student confirmed migration 0025, the rollback-only category SQL lab and category browser tests all passed. Local acceptance is student-reported. The automated category checkpoint is 290 API tests, six frontend URL tests, TypeScript and offline migration SQL. Next: Entra token verification and account mapping in an isolated development tenant.

## Phase 6.5 | Entra identity, API foundation (December 23, 2026)

- Category closeout PR #22 merged into develop, PR #23 promoted to main; deleted merged category branch and synchronized develop. Started feature/entra-identity. Student chose a dedicated development tenant.
- Added PyJWT crypto verification and fixed-tenant JWKS lookup with caching, explicit issuer/audience/tenant/client/scope/time/member checks; no trust in token roles or email. Verification only activates through explicit environment configuration.
- Migration 0026 introduces the restricted identity mapping function; first sign-in is requester, returning accounts preserve access, mixed-tenant database is rejected. No new tables. Added synthetic signed-token regression tests and rollback SQL lab.
- Verification: 317 API tests passed. Offline migration SQL generated; live migration and SQL lab remain pending. Browser sign-in, initial admin bootstrap and real tenant setup are next; no production authentication enabled.

### Phase 6.5 | Browser identity and isolated development database (December 23, 2026)

- The student registered single-tenant Dev API and Dev Web applications in their owner-controlled personal directory, and exposed the delegated access_as_user scope. The screenshots confirm the two registrations and the configured API permission. Final assignment, consent, and test-member setup still require confirmation.
- Added MSAL Browser 5.32.0 popup sign-in with the localhost redirect bridge and PKCE, application session in memory, attempted silent token renewal, and local sign-out. The demo token UI remains unchanged outside Entra mode. The Next development proxy uses a fixed separate loopback port (8002) in Entra mode, rather than the demo port (8001).
- Added a database startup guard and isolated catalog seed (no seeded identities or tickets). The app requires a local helpdesk_entra_dev database, with helpdesk_app rather than the migration-owner role. The IDs belong only in ignored local configuration. See docs/entra-development.md for setup and tests.
- Verification: 323 API tests, eight frontend tests, TypeScript and offline migration SQL generation passed. Live Entra authentication, database migration and SQL lab, first admin bootstrap and isolated file storage remain pending. No real school records or production authentication are authorized.

### Phase 6.5 | First live Microsoft sign-in and pause (December 23, 2026)

- The student confirmed creation of a non-admin development member, direct assignment to both enterprise applications, assignment-required settings, and grant of the reviewed delegated API permissions. Actual directory screenshots and identifiers are not committed.
- Created a separate local PostgreSQL database owned by the migration role; applied all migrations through 0026, seeded routing only, started the Entra API on port 8002 using the restricted app role and confirmed readiness. These are student-reported local results, not an independent repeat of the live database.
- Ran the frontend with npm run dev because pnpm was not on the shell PATH. Opened localhost:3000 (the registered redirect origin). Student explicitly confirmed Microsoft sign-in, ticket creation and sign-out/sign-in all passed. The existing demo environment remains separate; real campus data is out of scope.
- Learning point: MSAL requests a delegated API access token using PKCE, FastAPI verifies the token before provisioning the stable tenant/object identity, and PostgreSQL determines the account role and ticket scope. A sign-in is different from permission to perform a particular action.
- Pausing the project here by student request. On return, run the 0026 rollback SQL lab in the demo database, verify the demo regression and unassigned-member denial, confirm persistent account/ticket identity and renewal/expiry handling, then design a restricted first-admin bootstrap that cannot auto-promote an arbitrary user. Afterward continue archive/restore and operational counts before delivery automation. Live requester success does not mean production identity or private cloud storage is ready.

## Phase 6.5 | First administrator bootstrap and sign-in diagnostics (December 24, 2026)

- After restarting the servers the student encountered a generic Microsoft sign-in error; signing in via Chrome after retry succeeded. Added safe allowlisted MSAL error diagnostics and numeric AADSTS codes without exposing raw provider messages, credentials or tokens.
- Authentication answers who you are; authorization defines what you may do. Verified members always begin as requesters. The first HelpDesk administrator must be explicitly selected by a trusted local database operator, rather than inferred from email, Microsoft directory roles or first login.
- Migration 0027 adds the owner-only one-time bootstrap function, a nullable actor ID for the owner event, and a partial unique index to preserve a single bootstrap audit marker. The script previews the exact registered tenant/object identity and requires explicit PROMOTE confirmation. No new HTTP route or application table. Normal administrator changes continue using audited versioned API operations.
- Added a rollback-only lab for the isolated Entra database, before real promotion. Automated API tests: 325 passed; nine frontend tests and TypeScript passed; offline migration SQL generated. The isolated PostgreSQL initdb test was blocked by the sandbox shared-memory restriction. Live migration, rollback lab, administrator selection and real role acceptance remain pending.

### Phase 6.5 | First administrator live acceptance (December 24, 2026)

- New dedicated test members encountered Microsoft MFA-registration requirements. The student chose not to enroll those accounts at this time; no tenant-wide security policy was disabled. The eligible existing account successfully signed in and was explicitly selected for the HelpDesk-only first administrator role.
- Student confirmed migration 0027 and the bootstrap rollback lab passed, followed by the real owner-authorized promotion and successful administrator sign-in. The Manage accounts page displayed the requester-to-admin role change attributed to Database owner bootstrap. The bootstrap audit evidence is preserved. No personal identity identifiers or credentials are committed.
- Live acceptance is student-reported. Maintain the first-admin guard and use normal application role management for subsequent promotions. Pending: demo migration regression and 0026 rollback-only lab, live unassigned-member denial, independent role coverage with assigned MFA-enrolled accounts, session renewal/expiry. Continue archive/restore and operational counts using the separate demo environment.

## Phase 6.6 | Ticket archiving and restoration (December 24, 2026)

- Started a feature/admin-ticket-archive branch from the identity feature to preserve the unmerged Entra work. Demo acceptance does not imply live identity acceptance.
- Soft deletion uses the existing nullable deleted_at timestamp rather than SQL DELETE. Chose Closed-only archiving to keep active requests in support queues. Restoration changes visibility, not workflow status or resolution cycle.
- Migration 0028 adds a partial archive index, owner-only RLS policies and two tightly scoped functions. Transaction-local identity, row locks and optimistic version checks guard against unauthorized and stale operations. Archive/restore audit events record the actor and timestamp atomically; no new application tables or columns.
- Added three endpoints, developer proxy routes, an admin archive view with pagination and confirmation, and a Closed-ticket archive action. The existing audit history shows both events after restoration.
- Automated API tests: 339 passed; TypeScript passed; offline migration SQL generated. Live migration, database rollback lab and student browser acceptance are pending. No merge or live Entra database migration performed.

### Phase 6.6 | Demo acceptance and checkpoint (December 24, 2026)

- The student confirmed the supplied migration, rollback SQL lab and browser acceptance checklist worked. Preserve the distinction between student-reported demo acceptance and independently executed automated tests (339 API, nine frontend, TypeScript and offline migration SQL passed).
- Update the main README roadmap, requirements, API reference and database reference to reflect the accepted demo feature. The archive implementation is a stacked branch from feature/entra-identity; do not merge into develop/main until the outstanding live identity acceptance checks pass. No real Entra database migration or archive acceptance is claimed.
- Next: Phase 6.7 reconciled admin operational counts. Establish the metric definitions and a single read-only, role-checked aggregate query before adding charts; distinguish ticket intake from closed resolution cycles and keep full customizable layouts, analytics exports and historical performance in the expanded analytics milestone.

## Phase 6.7 | Reconciled admin operational counts (December 24, 2026)

- Phase 6.6 accepted archive checkpoint committed locally as be37b27 and pushed to the stacked remote feature/admin-ticket-archive branch. It is not merged while identity acceptance is outstanding. Started feature/admin-operational-counts from that checkpoint.
- SQL conditional aggregation uses `COUNT(*) FILTER (WHERE condition)` to calculate nine metrics together rather than counting a page in JavaScript or persisting redundant totals. The snapshot time is explicit. The status and priority groups each sum to the total; overdue overlaps Open and In progress and is not a fourth status.
- Added admin-only GET /api/v1/tickets/operational-counts with read-only transaction, authenticated RLS context and existing overdue expression. No new table, migration, privilege grant or personal information. Cards map back to the existing query helper, replacing stale filters and resetting page one while keeping the sort.
- Automated verification: 346 API tests, ten frontend tests and TypeScript passed. Student demo browser acceptance and Swagger reconciliation remain pending. Current state counts are distinct from historical cycle-based SLA and resolution analytics; date range, team/category charts, performance reports and saved layouts are not part of this first slice.

### Phase 6.7 | Demo acceptance and checkpoint (December 24, 2026)

- Initial browser message was "Could not load ticket counts." The running FastAPI process returned OpenAPI successfully but its schema did not include the new endpoint. The Next.js frontend had updated independently. The student restarted the backend with the demo launcher and confirmed testing was complete; no migration or dependency installation was needed.
- Recorded student-reported demo acceptance of the operational dashboard. Automated API (346), frontend (10) and TypeScript results were independently verified during implementation, distinct from student browser acceptance.
- Preserve the stacked identity/archive/operational-counts branches and do not merge into develop/main while remaining live Entra acceptance is open. Phase 7 quality and delivery automation is the next planned roadmap milestone; extended historical resolution analytics, interactive charts, reporting and saved layouts belong to the expanded analytics milestone.

## Phase 7.1 | Continuous integration foundation (December 25, 2026)

- Created the first GitHub Actions quality workflow with independent API, web and PostgreSQL jobs. CI runs automatically on changes so regressions can be caught before a merge; CD would automate delivery, which is intentionally not enabled yet.
- Python installs the pinned development lock; frontend installs the declared pnpm version and frozen lockfile, runs the Node tests and TypeScript, then compiles Next.js. No Kendo or Microsoft credentials are required.
- PostgreSQL 18 starts in a disposable service container. Migrations run as the schema owner, then restricted application-role labs verify real RLS and function privileges using fictional fixtures. A second empty schema tests owner-only Entra bootstrap with a synthetic tenant, not the live tenant.
- Local verification: 346 API tests, 10 frontend tests, TypeScript, offline migration SQL generation, workflow YAML parsing and whitespace validation passed. Node emitted existing module-type warnings; they did not fail tests. Hosted runner dependency installation, frontend build, online migrations and SQL labs remain pending until the first GitHub Actions run.
- No changes to application features, database schema, live Entra configuration or local data. See docs/ci.md for first-run acceptance. Keep the identity-related feature branches stacked until outstanding live acceptance is resolved.

### Phase 7.1 | First GitHub Actions run and workflow validation

- The first hosted workflow run (commit 396264b) reported failure. The screenshot did not include runner logs or the exact annotation.
- Found and corrected a workflow-context error: GitHub's `job.services` context is available in step-level environment definitions, not job-level `env`. The database job now discovers its disposable service ID and mapped port in its first step and writes them to `GITHUB_ENV` for later steps.
- YAML parsing, Bash syntax and the environment-file export with dummy inputs passed locally. The corrected hosted run still needs to be pushed and checked; this is not evidence that the API, frontend or SQL labs have passed on GitHub.

### Phase 7.1 | Hosted CI acceptance (December 25, 2026)

- Student confirmed all three jobs passed on the corrected workflow run #2 (commit 88d629d): API tests, frontend checks, and fresh PostgreSQL migrations and RLS. This is student-reported hosted acceptance; the hosted logs were not independently inspected.
- Phase 7.1 is complete for the planned CI foundation. No deployment, live Entra acceptance, or production release is implied. Keep the feature branch stacked while the outstanding live identity acceptance remains open.
- Next: Phase 7.2 linting and dependency security scanning. Establish repeatable checks and review a baseline before enforcing gates or upgrading dependencies.

## Phase 7.2 | Linting and dependency security (December 25, 2026)

- Added Ruff 0.17.8 with an explicit Python correctness-focused rule set, ESLint 10.17.0 with the matching Next.js 16.4.5 core-web-vitals and TypeScript configuration, and separate Python quality-tool lock with pip-audit 2.10.1. The frontend pnpm lock includes the new development tools; existing direct application package versions remain unchanged.
- Lint checks differ from tests: they statically detect likely coding problems without exercising the server or database. Ruff passed. ESLint initially found five existing effect-state errors and two missing hook dependency warnings. Tracked the five errors with file-and-rule-count suppressions instead of changing working UI behavior in an infrastructure change. Lint now passes with those two warnings; remove the baseline after targeted React refactoring and regression testing. ESLint 10 peer-range warnings from three Next config plugins are documented in docs/quality-security.md.
- Pip-audit checked both Python locks, and pnpm audit checked the frontend lock including development packages. All three reported no known vulnerabilities at scan time. Scanners detect published advisories, not all security defects; Python requirements are pinned but lack hashes. No automatic upgrades or ignored advisories.
- CI now has five independent jobs: API tests, frontend checks (including ESLint), Python lint/dependency audit, frontend dependency audit, and fresh migrations/RLS. Local API tests (346), isolated frontend tests (10), TypeScript, production compilation, pnpm frozen-lockfile verification, YAML parsing and whitespace validation passed. Hosted validation is still pending. No application source, local database, proxy or Entra changes.

### Phase 7.2 | Hosted acceptance (December 25, 2026)

- Student confirmed all five jobs passed on commit ed15728, including both dependency audit jobs, frontend lint/test/build, API tests and fresh migration/RLS checks. Hosted logs were not independently inspected. Phase 7.2 is accepted for the implemented foundation, with the React lint baseline, peer compatibility and future security hardening still tracked.
- Keep the CI work on the stacked feature/ci-quality branch until outstanding live Entra acceptance is complete.

## Phase 7.3 | Docker packaging and Compose foundation (December 25, 2026)

- An image packages the runtime and application; a container runs that image. Compose coordinates services, networks, startup order and a persistent named volume. Added separate API and web Dockerfiles, restrictive build contexts, and a four-service Compose project for a fictional PostgreSQL 18 volume, owner migration, restricted runtime API and production-mode web.
- This is a deliberately fail-closed smoke stack. Ports 18001 and 13000 are loopback-only; PostgreSQL is not published. The API starts without demo/Entra auth and rejects protected calls; the frontend displays the production sign-in placeholder and denies the dev proxy. No existing authentication safeguards or host databases were modified. The database roles use disposable, Compose-only credentials; no real data or secrets.
- Added sixth GitHub Actions job for build/start, migration head, seed and unscoped RLS denial, health/readiness, unsigned API denial, web placeholder and proxy denial. CI cleans up its disposable volume even on failure. Local Docker Desktop was not present, so hosted image builds and runtime smoke acceptance are pending, followed by local Mac rehearsal. See docs/containers.md.

### Phase 7.3 | Local Docker acceptance (December 25, 2026)

- Student installed Docker Desktop 4.103.0 on the Apple silicon Mac (Engine 29.10.2, Compose v5.8.1). The Compose configuration passed CLI validation. The sandbox could not access the Docker socket; the student ran the smoke script from Terminal.
- Student-provided terminal output on commit 9445751 shows all app images built in approximately 91 seconds, PostgreSQL/API/web healthy, the migration service exited, head h0028_ticket_archive confirmed, fictional fixtures inserted, health and readiness JSON returned, and the final smoke-check success message. The script checked restricted RLS and fail-closed API/web routes.
- Local packaging acceptance passed; still confirm the sixth GitHub Actions job before closing Phase 7.3. The smoke stack is separate from the host demo/Entra environment and is not a production release.

### Phase 7.3 | Hosted acceptance (December 25, 2026)

- Student confirmed all six GitHub Actions jobs passed on commit 9445751, including the container packaging smoke test. Local Apple silicon rehearsal also passed with terminal evidence. The hosted logs were not independently inspected. Phase 7.3 is complete for the intended fail-closed packaging scope; live sign-in and cloud deployment remain separate.

## Phase 7.4 | Azurite private storage development (December 25, 2026)

- Created a separate Compose project with Microsoft Azurite 3.37.0, an internal-only network, named volume and a non-root Python SDK probe. The official emulator image manifest supports amd64 and arm64. No Azure account, live credentials, real evidence, database changes or existing file-storage replacement. Production quarantine, malware scanning, access and completion remain future work.
- Blob storage separates object bytes from relational ticket metadata. The probe creates a unique private container, writes synthetic bytes under UUID names, checks byte count and SHA-256, denies overwrite and anonymous reads, tests a ten-minute single-object create-only SAS including read, overwrite, cross-object and expired-token denial, then deletes its own container. A SAS is a scoped credential, not malware scanning.
- Pinned SDK 12.30.3 to the emulator-supported 2026-06-06 API; 12.31.1 generates newer 2026-10-06 signatures. No bypass of version validation. The isolated SDK dependency lock passed pip-audit with no known vulnerabilities; this does not cover the OS or emulator's internal dependencies.
- Actual native Azurite 3.37.0 integration probe passed all checks, including HTTP 403 denials. The temporary native emulator was stopped. Ruff, Compose CLI validation, YAML and Bash checks passed. The added seventh GitHub Actions job and actual Docker Desktop rehearsal remain pending; the agent cannot access the Docker socket. See docs/azurite.md.

### Phase 7.4 | Docker and hosted acceptance (December 25, 2026)

- Student confirmed the isolated Docker storage rehearsal and all seven GitHub Actions jobs passed on commit 5a7316c. Hosted logs were not independently inspected. Phase 7.4 is complete for the emulator probe, not production storage integration or scanning.

## Phase 7.5 | Browser regression foundation (December 25, 2026)

- Playwright automates actual browser interactions and assertions. Unit tests check isolated functions; end-to-end tests connect the real UI, local API proxy, FastAPI endpoints and PostgreSQL RLS. The first four Chromium scenarios cover requester isolation and keyboard search/filter reset, unauthorized route denial, agent team/cross-team assignments and internal-note visibility, and administrator count-to-filter navigation and account directory.
- Added pinned Playwright 1.66.1, an isolated PostgreSQL 18 Compose project with ephemeral data, and an eighth CI job. Migrate as the owner, use the restricted runtime role, seed fictional fixtures, launch demo-only API with generated temporary tokens and run a separate Next.js dev server. No screenshots/traces/video, real credentials or existing database changes. Stop existing API and frontend before a local run; cleanup is scoped to the disposable project.
- Test discovery found four scenarios; TypeScript, production compilation, ESLint (two existing warnings), ten frontend unit tests, pnpm audit (no known vulnerabilities), Compose configuration and YAML/Bash checks passed. Chromium downloaded successfully. Docker socket access and native PostgreSQL shared memory are blocked in the agent sandbox, so full end-to-end execution is pending on the student's Mac or CI. See docs/browser-testing.md.
- No schema or application feature changes. The broader live Entra role, denial and session tests remain outstanding; preserve the stacked branch. Next after browser acceptance: responsive/accessibility review and further security hardening.

### Phase 7.5 | Local browser acceptance (December 25, 2026)

- Resolved the recurring pnpm PATH and permissions issue on the student's Mac by configuring npm's global prefix in the user-owned ~/.npm-global directory and adding its bin directory to ~/.zshrc, without sudo. Installed pinned pnpm 11.5.2, the frozen frontend dependencies and Playwright Chromium; Docker Desktop had to be started before the test run.
- Student-provided terminal output confirms a fresh PostgreSQL 18 container became healthy, migration head 0028_ticket_archive was reached, fictional fixtures were seeded, and all four Chromium scenarios passed in 14.4 seconds with one worker. Requester privacy, search and filter reset, account switching, staff-note authorization, agent access and admin count navigation passed. Cleanup removed the dedicated container, volume and network.
- Local end-to-end acceptance is complete. The eighth GitHub Actions job still needs hosted confirmation. No live Entra credentials, production data or existing development database were used in this test.

### Phase 7.5 | Hosted acceptance (December 25, 2026)

- Student confirmed all eight GitHub Actions jobs passed on commit aacdaa7, including Chromium browser regressions. Hosted logs were not independently inspected. Phase 7.5 is accepted for the first four fictional-account browser scenarios. Pause here before Phase 7.6 responsive design and accessibility; no implementation changes for that phase were made. The stacked branch remains unmerged while live Entra acceptance is outstanding.

## Phase 7.6 | Responsive layout and accessibility baseline

- Responsive design adapts layouts to small screens and zoom; accessibility also considers keyboard navigation, contrast, labels and assistive technology. Retained the existing appearance and native data-table semantics. Improved form/control sizing at narrow widths, wrap behavior and input borders; tables now scroll locally inside named focusable regions instead of forcing page-wide overflow.
- Added a visible-on-focus skip link and focus management on admin view transitions. Preserved ticket detail/new form focus restoration, made the conditional date control reference valid, and labeled the operational status group.
- Added pinned axe-core Playwright integration (4.14.1), plus four new test scenarios covering 320/390/768 CSS-pixel layouts, keyboard and focus, and WCAG A/AA scans for the native requester, agent and admin UI. The eighth existing CI job runs all eight scenarios without additional workflow jobs. No database, API, auth or real data changes.
- Test discovery listed eight scenarios. Next.js production compilation, TypeScript, ESLint (two existing hook warnings), ten frontend unit tests and pnpm audit (no known vulnerabilities) passed. A separate temporary mock-UI rehearsal was attempted, but the sandbox blocked Turbopack file watching and Chromium Mach-port access; Docker socket access remains unavailable. Full browser execution, manual accessibility review and hosted acceptance are pending. See docs/accessibility.md.

### Phase 7.6 | First local test run and corrections

- Student-provided Playwright output confirmed the real Chromium suite executed on the Mac against fresh PostgreSQL migration head 0028_ticket_archive. Five of eight scenarios passed; all four earlier functional regressions and the new 320px keyboard/table-scroll test passed. Three new checks failed. The isolated database/container/network were removed successfully.
- The requester new-ticket form already exposed a combobox named Category in the accessibility tree; the exact label-text selector could not match the nested select. Scope the test to the named form and use the accessible combobox role/name instead.
- The agent detail panel exceeded its available width at 320px. Removed intrinsic minimum-width pressure from reply/evidence grid tracks and native file inputs; make the priority label/control wrap on mobile. Improve failure diagnostics to report panel classes and element dimensions, without weakening the reflow assertion. A rerun is needed to confirm the precise overflow has been resolved.
- Axe reported label-content-name-mismatch on all nine operational count buttons. Use the native button name composed from the visible label and formatted count, with explicit separating whitespace. Update regression locators to match the accessible visible wording. No axe rules were disabled.
- Playwright outputs failure contexts under git-ignored web/test-results; test sources are under web/e2e. Chromium binaries are cached under the user's Library/Caches/ms-playwright on macOS. A rerun of all eight scenarios is needed before accepting Phase 7.6.

### Phase 7.6 | Second local test run and admin table containment

- Student output confirms seven of eight tests passed in 13.7 seconds. The requester form/axe scans, agent detail/axe scan, original four regressions and 320px keyboard test passed. The admin dashboard scan also passed before the admin account directory failed the 320px document reflow assertion (250px overflow). The database, volume and network were cleaned up.
- The directory places visually hidden account names in row-action buttons near the far-right column. Absolutely positioned labels without a positioned ancestor can extend page-level scroll bounds even though the table is locally scrollable. Establish positioning contexts on the table scroller and ticket-link buttons without hiding document overflow or removing accessible labels. Confirm on rerun.
- Added document-level overflow diagnostics (element tag, class, right edge and offset-parent class) and an assertion that the directory table remains horizontally scrollable and focusing the Manage Maya button does not cause document overflow. The layout limit and axe checks remain unchanged.


### Phase 7.6 | Expanded browser suite and test corrections

- All eight original Chromium functional/reflow/accessibility scenarios passed on the student’s Mac, including the corrected admin directory table containment. The expanded disposable suite now discovers 38 scenarios (24 additional workflow and six queue scenarios); the latest completed run reported five failures. Full acceptance is pending.
- Exact label selectors for nested selects were replaced by accessible combobox role/name selectors. Invalid demo sign-in now checks for denial of protected data and actions and API 401 responses instead of requiring the empty queue shell to disappear.
- Latest failures concerned one-shot simulated outages (effects may issue more than one request), alerts shared with the Next.js announcer, and Excel inline-string encoding. Keep simulated outage responses active until the corresponding error is observed; scope alerts to their named UI regions; parse both shared and inline string cells. Independently verified the XLSX parser against the real workbook writer with 28 ordered fictional rows plus the header. Keep privacy and count assertions in place.
- No production data or identity settings changed. Rerun the full suite; broader manual accessibility and hosted acceptance remain pending.


### Phase 7.6 | Local Chromium acceptance (December 25, 2026)

- Student terminal output confirms all 38 Playwright Chromium scenarios passed in 1.1 minutes. Independently inspected the saved JSON report: 38 expected, zero unexpected, zero skipped, zero flaky, duration 65.1 seconds. Migration 0028_ticket_archive, fictional fixtures and disposable Docker cleanup succeeded.
- The expanded suite verifies ticket submission/retry/idempotency, lifecycle and follow-ups, private/public conversations, attachments, optimistic concurrency, admin account/team/category controls, assignment/archive/audit, operational counts, reminders/escalations, search/filter/date/sort/URL state, pagination, XLSX contents and direct authorization denials. The five automated accessibility/reflow scenarios passed without disabling axe rules.
- Improved the port guard to use SO_REUSEADDR and a listening probe: a live listener is still rejected, while a recently closed address can be reused. Independently verified both cases. Do not run multiple disposable browser stacks concurrently.
- Native demo Chromium automated acceptance is complete. The earlier Firefox attempt recorded a browser-launch error, not completed cross-browser UI acceptance; WebKit, manual VoiceOver/zoom, Kendo, live Entra acceptance and the expanded hosted CI run remain outstanding. No production release or merge into main is implied.

### Phase 7.6 | WebKit and final local browser checkpoint

- The final code passed all 38 Chromium scenarios in 63.5 seconds and all 38 WebKit scenarios in 86.0 seconds. Inspected both saved JSON reports: zero unexpected, skipped or flaky tests. The production build passed; TypeScript and ESLint passed locally with the same two tracked React hook warnings.
- WebKit exposed missing arrow-key scrolling on focusable overflow tables. A shared handler scrolls the focused table region left or right while leaving keys on nested controls alone. The browser scenario now checks both directions. The local sign-in controls wait until React hydration before accepting input, avoiding a fast submission with no attached event handler.
- Firefox could not launch its temporary profile on this Mac, including in a minimal page test, so no Firefox UI acceptance is claimed. Hosted CI for the expanded branch, manual VoiceOver and zoom review, Kendo and remaining live Entra role/session checks still need completion. See docs/playwright-test-report.md.

### Phase 7.6 | Hosted expanded CI checkpoint (December 27, 2026)

- Independently inspected GitHub Actions run #10 on commit `349f084`: all eight jobs succeeded, including the hosted Chromium browser regressions, API tests, frontend checks, Python/frontend dependency audits, fresh migrations and RLS, container smoke and Azurite private storage. The run completed in 2m 44s. The frontend job retained two React Hook dependency warnings in `web/app/tickets-client.tsx`.
- This confirms the expanded hosted CI gate. Local WebKit 38/38 remains separate evidence; GitHub Actions currently runs Chromium only. Manual assistive-technology/zoom review, Firefox launch resolution, Kendo rendering, live Entra role/session checks and production hardening remain open.

### Phase 7.6 | Manual accessibility checkpoint (December 27, 2026)

- The student reported the manual device-width, keyboard, zoom and VoiceOver checklist was all good. Record this as user-reported acceptance; no assistive-technology transcript or measured contrast audit was captured. The automated axe scans and Chromium/WebKit results are separate evidence.
- A standalone Playwright Firefox launch attempted in the agent environment still exited before opening an application page (SIGABRT on this attempt). Docker Desktop was not running, so the isolated full suite was not started. Firefox remains unverified; investigate the browser runtime on the student's Mac before claiming three-engine acceptance.

### Phase 7.6 | Firefox launch workaround (December 27, 2026)

- The student ran a standalone probe from the web directory with `CFFIXED_USER_HOME` pointing at a new temporary directory. It printed `Firefox launched`, confirming the browser can start when its app-data root is isolated. The probe then reported `ENOTEMPTY` while immediately deleting that temporary directory, after the browser closed. No HelpDesk pages or tests ran in this probe.
- Updated the disposable browser-test runner to provide the isolated app-data root only to Firefox on macOS, stop services before cleanup, retry removal, and report the precise directory if cleanup still fails. The 38-scenario Firefox run is pending; Chromium and WebKit results are unchanged. This follows the macOS 27 profile-access investigation in microsoft/playwright issue #42768 without changing system privacy permissions.

### Phase 7.6 | Firefox full browser acceptance (December 27, 2026)

- The student ran the disposable full stack with the isolated Firefox app-data root. All 38 Playwright scenarios passed in 1.2 minutes. Inspected `web/playwright-report/firefox-results.json`: 38 expected, zero unexpected, skipped or flaky, duration 74.1 seconds. Migration head 0028 applied, fictional fixtures loaded, and Docker removed the dedicated container, volume and network.
- The runner then warned that it could not delete one Firefox-only temporary directory after five attempts. Inspection showed only `Documents`, `Downloads` and `Library/Application Support` directories, separate from the token log and attachment files. Keep the primary test-data cleanup strict, but report Firefox app-data cleanup separately so a macOS privacy restriction does not turn 38 passing browser assertions into a failed test exit. Three Playwright engines are now locally accepted for the native demo UI; Kendo and live Entra remain separate.

## Phase 7.7 | Pooled connection identity isolation (verified December 27, 2026)

- Kendo rendering remains optional because no local license is configured. Moved to the core database isolation work. Existing request handlers bind verified account ID and role with transaction-local settings, but the earlier SQL lab did not exercise physical connection reuse after commit or rollback. SQLAlchemy's rollback on pool return also does not reset session-level settings.
- Added a checkout guard that clears HelpDesk identity and helper flags before a pooled PostgreSQL connection is handed to another operation. A disposable CI integration script checks restricted role and RLS activation, exact fictional ticket visibility across the same backend, no identity between requests, rollback, concurrent checkout and a deliberately session-level admin setting. CI now runs it against the migrated and seeded runtime database.
- Local API suite passed 346 tests and the new script compiled. GitHub Actions run #15 on `bb67db6` passed all eight jobs, including the new pooled identity integration check against a disposable PostgreSQL database and the hosted Chromium regressions. No live identity settings, existing database records or credentials changed.

## Phase 8 | Azure staging configuration (implementation, live acceptance pending)

- The existing production web build was intentionally a placeholder. Added a runtime staging opt-in so one built image can render Microsoft sign-in only with valid staging tenant/app IDs, a fixed HTTPS public origin and a fixed HTTPS API origin. Local demo and local Entra ports stay unchanged. The proxy rejects incomplete configuration before forwarding a Bearer token.
- The API now requires explicit staging mode, Entra authentication, the restricted `helpdesk_app` role, a separate `helpdesk_staging` database and certificate-verified TLS. Demo authentication cannot run in staging. Local Entra still requires its loopback-only database.
- Local verification: 353 API tests, TypeScript, 11 Node tests, production build, ESLint (two existing effect dependency warnings), and a three-mode production server smoke test passed. GitHub Actions run #17 on `b28e8c9` passed all eight jobs, including the new production build smoke test and hosted Chromium regressions. Azure provisioning, real staging identity checks, backups, telemetry and private scanned attachment storage remain pending. No Azure resources or user records were changed. See `docs/staging.md`.
- Staging file safety follow-up: hide the unavailable attachment control in ticket details and reject attachment requests at the web proxy before a token can reach the API. The local demo keeps its existing attachment workflow.
- GitHub Actions run #19 on `43d83c3` passed all eight jobs, including Chromium, production frontend configuration checks, API tests, dependency audits, migrations/RLS, container packaging and private storage smoke. This verifies the staging attachment guard in hosted CI. No Azure subscription or staging resources exist yet; the Azure account choice and cost review precede provisioning.
- Staging API attachment defense: persist the validated deployment mode on application state and reject listing, upload and download before accessing the database or local storage, even if a local storage object is accidentally attached. A regression test covers all three routes and confirms no storage or database calls. All 354 API tests passed locally. GitHub Actions run #21 on `aacf9f0` passed all eight jobs, including hosted Chromium and Python lint.
- Staging request diagnostics: generate an API request ID rather than trusting a caller-provided value, send it as `X-Request-ID`, and log only that ID, method, matched route template, status and elapsed milliseconds. Unmatched paths use a fixed label and unhandled failures record status 500. Disable Uvicorn's raw access log in the packaged container; the web proxy passes valid upstream IDs back to the browser. Tests prove the log omits a ticket UUID, file name, query and bearer token. Locally, 357 API tests, 11 frontend unit tests, TypeScript, production build and staging smoke passed; ESLint reported only the two existing React Hook warnings. GitHub Actions run #23 on `cef2054` passed all eight jobs, including container packaging and hosted Chromium. Azure ingress log settings remain pending.
