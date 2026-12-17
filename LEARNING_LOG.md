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

This covers the six HelpDesk Lite tables defined through migration `0007_start_work`. **PK** means primary key, **FK** means foreign key, and **nullable** means the value can be missing.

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
| `follow_up_of_id` | UUID | Optional FK to `tickets.id` for the planned linked follow-up workflow. |
| `request_id` | UUID | Submission ID from the form. Unique per requester, so a retry can find the original ticket. |
| `title` | TEXT | Short description shown in the list. |
| `description` | TEXT | Full report shown in ticket details. |
| `impact` | TEXT | The requester’s report of how much the issue affects their work. |
| `status` | TEXT | Current state. Defaults to `open`. The schema also allows `in_progress` and `closed`. |
| `priority` | TEXT | Staff priority. Nullable while awaiting triage. |
| `version` | INTEGER | Edit counter starting at 1. An update with an old version can be rejected. |
| `cycle_no` | INTEGER | Resolution cycle number starting at 1. Supports the planned reopening workflow. |
| `created_at` | TIMESTAMPTZ | When the ticket was created. |
| `updated_at` | TIMESTAMPTZ | When the ticket was last updated. Used to order the queue. |
| `cycle_started_at` | TIMESTAMPTZ | Start of the current resolution cycle. |
| `closed_at` | TIMESTAMPTZ | When the ticket was closed. Nullable while open or in progress. |
| `deleted_at` | TIMESTAMPTZ | Archive timestamp. Nullable for tickets in normal results. |
| `sla_started_at` | TIMESTAMPTZ | Optional start of the service-level deadline. |
| `due_at` | TIMESTAMPTZ | Optional timestamp for the service-level deadline. |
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

### Database functions and the migration tracker

- `capture_ticket_submission()` runs before inserting a ticket and saves the original submission for retry checks.
- `check_agent_ticket_transition()` runs before ticket updates by the application database role. It currently allows a claim or starting work and requires the version to increase by one.
- Alembic maintains a separate `alembic_version` table. Its `version_num` column tracks the applied migration revision.

### Follow-up | Resolve and close verified

Jo closed **Lab network adapter** with a public resolution, and Leo opened the same ticket and read the note. The `tickets` row holds the current status, and the `resolutions` table stores the note and closure details for that cycle. The `audit_log` entry records the status change from `in_progress` to `closed`.
