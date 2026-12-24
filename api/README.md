# HelpDesk Lite API

From this directory, use Python 3.14 to set up the development environment and run the smoke test.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pytest -q
```

For a runtime-only install, use `.venv/bin/python -m pip install -r requirements.txt`. Keep `requirements-dev.lock` next to it because the runtime manifest uses the tested versions as constraints. For local development, use the full development lock above, which also installs pytest and HTTPX.

Start the server on your Mac.

```sh
.venv/bin/python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/health for the JSON response or http://127.0.0.1:8000/docs for the interactive API documentation.

The health route checks that the HTTP process responds. It has no database or sign-in dependency. Ticket routes will follow the [ticket API contract](../docs/ticket-api.md).

## PostgreSQL readiness

Set DATABASE_URL in the server process environment to a SQLAlchemy PostgreSQL URL using the postgresql+psycopg driver. For local development, use a dedicated HelpDesk Lite database and its application login. Keep credentials outside Git.

With the API running, GET /ready returns 200 and {"status":"ready"} when PostgreSQL answers SELECT 1. An unset URL or failed connection returns 503 and {"status":"unavailable"}. GET /health still returns 200 while the API responds. Readiness checks connectivity. Schema migrations and ticket access are verified separately.

## Create and migrate the local database

From the API directory, use the following examples with your local PostgreSQL admin account. Replace postgres if your admin has a different name. On this Mac, the tools are in /Library/PostgreSQL/18/bin if they are missing from PATH. The createuser commands prompt for passwords for the new roles.

```sh
createuser -h 127.0.0.1 -U postgres -P helpdesk_owner
createuser -h 127.0.0.1 -U postgres -P helpdesk_app
createdb -h 127.0.0.1 -U postgres -O helpdesk_owner helpdesk_lite
```

Use libpq's password file or provide PGPASSWORD privately for the command you are running. Use the owner password for the migration and the separate application password for FastAPI. Keep both out of shell history and Git.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head

# Optional fictional accounts and Networking category for local development.
psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_lite -f seeds/local.sql

DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m uvicorn app.main:app --port 8001
```

Open http://127.0.0.1:8001/docs and execute GET /ready. Port 8001 lets you use the new configuration if an earlier API is still running on 8000. The application role needs connectivity for this check. The ticket read migration grants the application role SELECT on tickets and team memberships, subject to row-level security. The API still needs to supply authenticated identity in each transaction before it can read tickets. Full-text search also comes in a later migration.

To review the migration without connecting to a database, run .venv/bin/python -m alembic upgrade head --sql.

## Verify ticket read protection

After applying the migrations, connect as helpdesk_app and run the following SQL in the dedicated local database.

```sql
SELECT row_security_active('public.tickets');
SELECT count(*) FROM public.tickets;
```

Expect true and zero without a request identity. To check role-specific visibility with populated fixtures, run the [disposable RLS lab](../docs/rls.md). The migration assumes the roles and public schema in the setup above. It adds no write permissions. Only a trusted backend should hold the application database credentials, since the policies rely on transaction settings assigned by that backend.

## Try Maya and Leo in Swagger

Apply all migrations and run seeds/local.sql as the local database owner first.
Stop any previous process using port 8001 before starting the local launcher.

```sh
DEV_AUTH=1 DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m app.dev --prompt-password
```

Enter the helpdesk_app password when prompted. The launcher verifies the database connection before printing tokens. Open http://127.0.0.1:8001/docs. Click **Authorize** and paste Maya's generated token from the launcher terminal. Execute GET /api/v1/tickets and expect **Wi-Fi offline**. Sign out of Swagger authorization and repeat with Leo's token. Expect **Slow network** and no Maya ticket.

These tokens are regenerated each time the launcher starts. The launcher binds only to loopback, accepts only the seeded Maya, Leo, Jo, Kim, and Ari identities, and loads account status from PostgreSQL on each request. The regular app.main:app entry point does not use this sign-in mechanism.

## Create a ticket in Swagger

Apply the latest migration with the owner login, then restart the local launcher and authorize with the new Maya token. Expand POST /api/v1/tickets and paste:

```json
{
  "request_id": "c5a36bfe-468f-4933-98f4-95bdaa3502ff",
  "title": "Wi-Fi drops in the library",
  "description": "The connection drops after a few minutes.",
  "category_id": "d216d463-ffff-486f-ae39-9fd066021803",
  "impact": "workaround"
}
```

The first request should return 201. Execute the same request again and expect 200 with the same ticket ID. Change the title without changing request_id and expect 409. Add requester_id to the request and expect 422. Open the returned path with GET /api/v1/tickets/{ticket_id} as Maya, then try the same ID as Leo and expect 404.

## Rehearse the agent queue as Jo

Re-run seeds/local.sql as helpdesk_owner on the local database and restart the local launcher. The seed adds Jo to Hardware. In Swagger authorize with the Jo token. GET /api/v1/me should return role agent. GET /api/v1/tickets should include Printer paper jam (Jo’s team) and Lab network adapter (assigned to Jo across teams). Wi-Fi offline and Slow network should stay out of Jo’s results. Use Maya or Leo to keep testing requester behavior. This change requires no new migration.

## Rehearse claiming a ticket

Apply the latest migration as helpdesk_owner and restart the local API. In the web app, sign in as Jo, open **Printer paper jam**, and select **Claim ticket**. Expect **Assigned to you** and status **Open**. The detail response now has Jo's assignee ID and an incremented version.

For the conflict check, open the same unclaimed ticket in two tabs before claiming it. Claim in the first tab, then use the stale claim button in the second tab. The second request should return 409 and refresh the details. A requester calling the claim endpoint receives 403. The migration adds an audit record on successful claims; an audit failure rolls the assignment back.

## Start work as the assigned agent

Apply the latest migration as helpdesk_owner and restart the local API. Sign in as Jo and open **Lab network adapter**, which is seeded as assigned to Jo and Open. Choose **Start work**. The ticket should remain assigned to Jo and change to **In progress** in both the details and the queue. The API records the old and new status in the audit log in the same transaction. A stale version returns 409.

## Resolve a ticket and verify the public note

Apply the latest migration as helpdesk_owner and restart FastAPI. In the web app,
sign in as Jo and open **Lab network adapter**. If it is Open, select **Start work**
first. Enter a public resolution and select **Resolve and close**. Expect **Closed**
and your note on the detail screen. Switch to Leo, who requested this sample ticket,
and verify that he can open it and read the same resolution. The API stores the
resolution and audit entry in the same transaction as the status change. Alert
delivery is a separate feature.

## Reopen a ticket in Swagger

Apply migration 0009 as helpdesk_owner and restart FastAPI. In Swagger, authorize
with Leo's new token and call GET /api/v1/tickets/{ticket_id} for **Lab network
adapter**. Confirm the status is Closed and copy its current version. Then call
POST /api/v1/tickets/{ticket_id}/reopen with {"version": n}, using that version
number in place of n. The response should show Open, an incremented version and
Jo's previous note in resolution_history. Use a newly closed ticket if the
sample is past its displayed reopen_deadline.

Try the same ID as Maya and expect 404. A second attempt as Leo returns 409
because the first request already reopened it. Reopening is allowed strictly
before the displayed deadline. The UI action and linked follow-up are separate
steps.

## Test linked follow-ups

Apply migration 0010 as helpdesk_owner and restart FastAPI. If you do not have an
expired ticket, run the optional fixture after the normal local seeds:

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner \
  -d helpdesk_lite -W -f seeds/expired_ticket.sql
```

In the web app, sign in as Leo and open **Intermittent lab Wi-Fi**. Select
**Create linked follow-up**, complete the form and submit it. The new ticket has
its own ID and starts Open. In its details, **View original ticket** opens the
closed ticket and its resolution. The fixture creates a separate ticket and
does not change existing tickets.

The Swagger endpoint is POST /api/v1/tickets/{ticket_id}/follow-ups. It accepts
the same JSON as normal ticket creation. Expect 201 for a new submission, 200
with the same ID on a retry, 409 if the original's window is still open and 404
if the caller cannot see the original.

## Triage a ticket

Apply migration 0011 as helpdesk_owner and restart FastAPI. Sign in as Jo and
open a visible Open or In progress ticket. Choose **High** and select **Save
priority**. Check the details and queue show High. The ticket details show a
resolution target four hours from first triage. Changing the priority changes
the target using the same original start time. Switch to the requester and
verify that the priority is visible and there is no edit control.

In Swagger, PATCH /api/v1/tickets/{ticket_id} accepts the current version and a
priority of low, normal or high. A requester gets 403. A stale version or
closed ticket gets 409. The SLA timing is saved now. Reminders and escalations
are still separate work.

## Test the overdue queue filter

Restart FastAPI with the updated code. This change uses existing database
columns and requires no new migration. If there are no overdue tickets yet,
run the optional fixture after the normal local seeds:

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner \
  -d helpdesk_lite -W -f seeds/overdue_ticket.sql
```

Sign in as Jo and turn on **Overdue only**. **Projector won’t turn on** should
appear with an **Overdue** badge in the queue and in its details. Switch to Leo
and confirm the filter does not reveal that ticket. In Swagger, use
GET /api/v1/tickets with overdue_only=true to check the same result.

A ticket becomes overdue at its deadline while Open or In progress. Closed
tickets and tickets without deadlines do not count. Refresh the list or reopen
the detail view to recalculate as time passes.

## Test a manual deadline reminder

Apply migration 0012 as helpdesk_owner, restart FastAPI, and use Jo's new token.
To make a test ticket immediately eligible, run this from the API directory
after the normal local seeds. Each run adds a new sample ticket due in 45 minutes.

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner \
  -d helpdesk_lite -W -f seeds/reminder_ticket.sql
```

In the **Ticket Queue**, select **Check for reminders**. The new **Lab monitor
flickers** ticket should appear in **Deadline reminders**. Run the check again
and expect **No new reminders** with the same entry still visible. For a
negative check, seed another sample, start and close it as Jo before running
the check, and confirm the closed sample does not get a reminder.

Swagger exposes GET /api/v1/deadline-reminders and POST
/api/v1/deadline-reminders/check. The manual check scans only open or in-progress
tickets assigned to the signed-in agent, from 75% of the SLA window up to
its deadline. A unique ticket-and-cycle key prevents duplicate reminders.
The panel displays the latest 25 visible reminders. This first version
does not scan unassigned team tickets or run in the background.

## Run automatic deadline reminders

Apply migration 0013 as helpdesk_owner. Keep FastAPI and the web app running.
Start the worker in a separate Terminal tab from the API directory:

```sh
DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m app.reminder_worker --prompt-password
```

The worker checks immediately, then every 60 seconds. It handles up to 100
eligible tickets per check. Only tickets assigned to an active agent are
included. Unassigned tickets and admin escalation are separate work.

For a quick test, load seeds/reminder_ticket.sql, then add --once to the
worker command. It should report one new reminder if the sample is the only
eligible ticket. Run the same command again and expect zero. Jo’s queue
refreshes the reminder panel every 30 seconds. Use Control+C to stop a running
worker. The worker has no browser endpoint and does not send email.

## Test the admin escalation queue

Apply migration 0014 as helpdesk_owner. Run seeds/local.sql again to create
Ari's admin account, then restart FastAPI for her new token. Run
seeds/escalation_ticket.sql as helpdesk_owner to insert a fresh unassigned
**Projector escalation test** ticket. Each run creates a separate sample
and leaves any older, closed projector ticket unchanged. Restart the worker with the instructions above.
For a single run, add --once.

Sign in as Ari and check **Overdue escalations**. The worker records one
escalation per ticket cycle, including unassigned tickets. The panel shows
the first 25 still-overdue escalations, ordered by their current deadline.
The second worker run should report zero new escalations if no other ticket
became overdue. When the ticket closes, it drops out of the queue while the
database keeps its escalation record. Jo and requesters cannot read this
admin queue.

## Test public resolution history

Apply migration 0015 as helpdesk_owner and restart FastAPI. Previous resolutions
and reopening events are copied from the existing database using the actors'
current display names. New events save the display name at the time of the action.

1. Sign in as Jo and resolve an In progress ticket assigned to her. If needed,
   use **Lab network adapter** after its requester reopens it.
2. Open the same ticket as its requester. For **Lab network adapter**, sign in
   as Leo. **Resolution history** should show **Resolved by Jo**, the timestamp,
   and the public note. Reopen it before the deadline and look for **Reopened by Leo**.
3. In Postman, send GET /api/v1/tickets/{ticket_id} with the requester’s token.
   Check public_history for both entries. Use a different requester’s token
   and expect 404. The response does not include raw audit log records.

## Test admin ticket audit history

Apply migration 0016 as helpdesk_owner, then restart FastAPI in local dev mode
and use the fresh tokens from its terminal output.

1. Sign in to the web app as Ari and open **Lab network adapter**. Look for
   **Audit history** with each action, its actor, timestamp, and any before and
   after values. **Resolution history** still shows public resolution events.
2. In Postman, send a GET request to
   http://127.0.0.1:8001/api/v1/tickets/50000000-0000-4000-8000-000000000004/audit
   with Ari's bearer token. Expect 200 and look for `items` and `has_next`.
3. Send the same request with Leo's or Jo's token. Expect 403. Open the ticket
   normally as Leo and confirm **Resolution history** is still visible.

## Test ticket search

Restart FastAPI and use its fresh account tokens. Search matches case-insensitive
text inside titles and descriptions, or an exact ticket UUID. Status and Overdue
only can be combined with search, and the total counts visible matches across pages.

1. Create a ticket titled **Search demo printer Maya** as Maya and one titled
   **Search demo printer Leo** as Leo. Save Leo's ticket ID.
2. Enter `Search demo printer` under **Search tickets** and click **Search**.
   Each requester should see only their own ticket. Ari should see both.
3. As Maya, paste Leo's exact ticket ID and search. Expect **0 tickets**.
   As Leo, the same ID should return his ticket.
4. Search for the shared phrase again and select **Closed** while the tickets
   are open. Expect zero results. Select **All statuses**, then use
   **Clear search** to return to the unsearched queue.
5. In Swagger or Postman, try
   `GET /api/v1/tickets?q=Search%20demo%20printer&page_size=1` as Ari.
   Expect one item with a total of two. Add `&page=2` to see the other item.

## Test the Excel ticket export

Install the workbook dependency from the API directory with
`.venv/bin/python -m pip install -r requirements-dev.lock`, then restart
FastAPI and sign in with a fresh token. Search and status filters apply to the
workbook. The export includes every matching page in queue order, up to 50,000
rows. A search with zero matches produces the column headings.

1. Search `Search demo printer` as Maya and click **Export to Excel**.
   Open **helpdesk-tickets.xlsx** and confirm it only includes Maya's match.
   Repeat as Leo, then as Ari. Ari should see both matches.
2. In Swagger or Postman, send
   `GET /api/v1/tickets?q=Search%20demo%20printer&page_size=1` as Ari. Compare
   both list pages to the two rows in the download from
   `GET /api/v1/tickets/export.xlsx?q=Search%20demo%20printer`.
3. Set **Closed** while both tickets are open and export again. The workbook
   should contain only the headings. The same endpoint requires a bearer token.
4. Create a ticket titled `=1+1`, search for it, and download the workbook
   from that account. Its title should appear literally as `=1+1`.

## Test ticket attachments (migration 0021)

Use the private local schema-owner password to apply the new migration. Do not paste credentials into chat or Git.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/attachments.sql
```

Restart the loopback local API using the standard dev launcher and enter the runtime password. Sign in with a fresh generated token. The local store is under `api/uploads/` (ignored by Git). Use only synthetic files, never real campus evidence.

1. As Maya, open an Open hardware ticket (create one if needed), upload a small PNG, then refresh and download it. Confirm the bytes match.
2. Repeat with a fictional JPEG and PDF. Try a text file renamed to PNG and a file larger than 5 MiB; expect rejection and no attachment row.
3. Switch to Jo and Ari; both should see/download evidence on Maya's hardware ticket. As Leo, the ticket and attachment are inaccessible. In Swagger, copy Maya's ticket and attachment UUIDs, authorize as Leo and call the download route; expect 404.
4. Close a test ticket using its normal workflow. Verify previous evidence remains downloadable but the upload form is absent; a direct POST on a closed ticket receives 409.
5. Confirm the filename does not appear in global search or Excel. Verify a new upload does not change ticket version, status or SLA.

For the Swagger binary POST, enter `request_id` (a new UUID) and `file_name` including the extension, then supply the matching file as application/octet-stream. Repeat with the same UUID and same bytes/name to expect 200 without a duplicate. Change the filename or file contents while keeping the UUID to expect 409.

## Test admin assignment (migration 0022)

From `api/`, apply the migration using the private owner password, seed Kim without altering existing tickets, and run the rollback-only SQL lab as the restricted app role.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_lite -f seeds/assignment_agent.sql
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/admin_assignment.sql
```

Restart the local API and web app; use fresh tokens. Create a Networking ticket as Maya. As Ari assign Jo, then sign in as Jo to confirm access and start/triage it. As Ari reassign Kim while In progress; verify the SLA and routing did not change and audit records both actions. Jo must lose visibility of this Network ticket, and Kim must be able to see and resolve it. Closed tickets must not be assignable. In Swagger verify Maya/Jo get 403 on both admin assignment endpoints, a stale version gets 409, and assigning to a requester gets 422. Repeating the current assignee with the current version should not create an extra audit record.

## Test admin account management (migration 0023)

From `api/`, use the private migration owner password and then the application password for the rollback lab. No reseed is required if the five fictional accounts already exist and Ari is the only active admin.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/admin_accounts.sql
```

Restart the API and frontend. In Ari's Manage accounts view, search Maya and promote her to Agent. Check `/api/v1/me` with Maya's token and the changed queue. As Ari deactivate Maya, then try her token (403); reactivate and restore Maya to Requester. Confirm history records the actor and old/new values. Try changing Ari to Agent or Inactive while Ari is the sole active admin (409). In Swagger authorize with Jo or Leo and try all account routes (403). With Ari, reuse an old version after a successful change (409); an identical current-version save creates no extra audit. Restore demo roles at the end.

## Test admin team management (migration 0024)

From `api/`, with private owner credentials (no reseed):

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/admin_teams.sql
```

The lab expects Ari active admin, Jo active agent in Hardware only, and the active Networking category. It creates synthetic tickets and a test team within a transaction and rolls back all changes. Look for the success NOTICE and ROLLBACK.

Restart API and frontend, use fresh tokens. As Ari, open Manage teams. Create a fictional team, rename it, add Jo, confirm audit and version changes; deactivate and reactivate the team, verifying that members remain and adding is blocked while inactive. Attempt to deactivate Network (409 due to active category). Confirm a duplicate name conflicts regardless of case. Add Jo to Network, sign in as Jo and verify Network tickets become visible. Remove Jo from Network as Ari, then verify team-only visibility disappears while directly assigned tickets remain visible. Restore Jo's original membership. In Swagger verify Jo/Maya get 403 on admin team routes, an old team version returns 409, an ineligible requester returns 422, and an identical current-version mutation doesn't append audit. Do not hard-delete test teams; leave the fictional test team inactive.

## Test admin category management (migration 0025)

From `api/`, use the migration owner credentials and then the separate application credentials (no reseed required).

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/admin_categories.sql
```

Restart API/frontend and use fresh local tokens. As Ari, open Manage categories; create a fictional category routed to Hardware. Submit a ticket in it as Maya. As Ari reroute it to Network and submit a second ticket as Maya. Verify the first remains Hardware and the second Network. Rename, deactivate and reactivate the category; verify that inactive choices disappear from the requester form while old tickets remain. Test duplicate names, inactive team routing and version conflicts in Swagger. Jo and Maya must get 403 on admin category routes. Review audit snapshots. Leave the fictional test category inactive at the end.

## Test Entra account mapping (migration 0026)

The API identity slice is opt-in and the fictional sign-in is unchanged. From `api/`, install the updated Python dependencies and use the private local owner and application passwords as before.

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/entra_accounts.sql
```

Expect the success notice and ROLLBACK. This lab uses synthetic identities only and does not enable Entra authentication. Restart your normal demo API and check that the existing fictional tokens still work. See [development tenant setup](../docs/entra-development.md) for the next milestone.

### Live Entra requester milestone (December 23, 2026)

The student applied migrations through 0026 in the isolated helpdesk_entra_dev database, seeded only the routing catalog, started the restricted Entra API on port 8002 and confirmed readiness. They also confirmed Microsoft sign-in, ticket creation, and sign-out/sign-in. This does not establish that migration 0026 has been applied to the demo database or that the rollback lab has run there. See the full [Entra development guide](../docs/entra-development.md) for repeatable startup steps and outstanding acceptance checks.

### First administrator bootstrap (migration 0027)

The student confirmed migration 0027, the owner-only rollback lab, the explicit first administrator promotion and the resulting account audit history in the isolated Entra database. The bootstrap function is not available through HTTP or the runtime role. Do not repeat it after successful setup; manage subsequent account roles through the admin interface. See [Entra development guide](../docs/entra-development.md).

## Ticket archive (Phase 6.6)

Apply migration 0028 using the existing owner-only migration command against the seeded demo database. Run the rollback-only lab with the restricted app role:

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -f ../tests/rls/ticket_archive.sql
```

The lab creates a fictional closed ticket and verifies role denial, stale version and active-ticket rejection, normal RLS invisibility, archive actor, restoration and audit events. It rolls back all changes. No live Entra migration is required for this demo acceptance.
