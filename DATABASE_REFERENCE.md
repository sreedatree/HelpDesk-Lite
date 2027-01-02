# Database reference

Current migration definitions through `0029_workspace_preferences` (new table; live migration/RLS verification pending). Prior `0028_ticket_archive` demo migration and rollback lab passed according to student acceptance. Prior `0027_first_admin_bootstrap` (0027 applied successfully in the isolated Entra development database, student-reported, with bootstrap rollback lab and live administrator audit confirmed; separate demo regression lab remains pending); migration 0019 previously verified. Migration 0017 grants restricted access to team names; migration 0018 adds a scoped function to read participant display names without granting direct user-name access. Migration 0018 adds no tables or columns. Subsequent updated-date filtering, sorting, and URL persistence use the existing schema and require no migrations. Migration 0019 adds public replies; migration 0020 adds isolated staff notes. This reference describes **17 application tables and the Alembic migration tracker**, not proposed future tables. PostgreSQL is the source of truth; the [migrations](api/migrations/versions/) define the schema and the [RLS lab](docs/rls.md) demonstrates access.

**PK** = primary key; **FK** = foreign key; **nullable** = SQL NULL is permitted. All columns are NOT NULL unless explicitly described as nullable or optional. UUID is a unique identifier type; TIMESTAMPTZ is PostgreSQL's timezone-aware timestamp; JSONB stores structured JSON in a queryable binary representation.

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
| `account_version` | INTEGER | Migration 0023. Positive version starting at 1; real access changes advance it to prevent stale writes. |

### `workspace_preferences`

Added by migration 0029. One optional row per verified user. No access tokens or other credentials are stored here.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `user_id` | UUID | PK and FK to `users.id`, cascading delete. |
| `theme` | TEXT | `system`, `light`, or `dark`; defaults to `system`. |
| `density` | TEXT | `comfortable` or `compact`; defaults to `comfortable`. |
| `sidebar_collapsed` | BOOLEAN | Defaults to false; remembered sidebar state. |

Forced row-level security allows `helpdesk_app` only its current `app.user_id` row, with no admin bypass. SELECT and INSERT plus UPDATE of only the three preference columns are granted; no DELETE grant. Checks constrain theme/density; absent row returns API defaults without inserting. API writes set identity transaction-locally and atomically upsert only supplied settings. Downgrade drops this new table and its preferences, not tickets or accounts. Offline migration SQL was checked; real database acceptance is pending.

### `teams`

Defines support queues such as Hardware and Network.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK for the team. |
| `name` | TEXT | Unique team name; migration 0024 adds case-insensitive trimmed uniqueness. |
| `is_active` | BOOLEAN | Whether the team is active and eligible for new routing. Defaults to true. |
| `team_version` | INTEGER | Positive counter starting at 1; metadata and actual membership changes increment it. |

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
| `name` | TEXT | Unique label shown in the form, such as Networking; trimmed case-insensitive uniqueness since 0025. |
| `team_id` | UUID | FK to `teams.id`. Supplies the default routing team for a new ticket. |
| `is_active` | BOOLEAN | Whether requesters can still choose the category. Defaults to true. |
| `category_version` | INTEGER | Positive counter starting at 1; metadata and routing changes increment it. |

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
| `actor_name` | TEXT | Display-name snapshot captured on insert (older rows backfilled in migration 0016). |

### `category_audit_log` (migration 0025)

Admin-only category configuration history; real changes and audit insert are atomic. No direct app-role read/write grants; owner-only FORCE RLS policy.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, generated event identifier. |
| `category_id` | UUID | FK to categories; subject of the audit event. |
| `actor_id` | UUID | FK to administrator. |
| `actor_name` | TEXT | Actor display-name snapshot. |
| `action` | TEXT | created or updated. |
| `details` | JSONB | Before/after name, team ID/name and active state. |
| `occurred_at` | TIMESTAMPTZ | Server-generated event time. |

### `team_audit_log` (migration 0024)

Admin-only team history; real changes and audit are atomic. No direct app-role read or write grant; owner-only FORCE RLS policy.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, generated event identifier. |
| `team_id` | UUID | FK to teams; history belongs to this team. |
| `actor_id` | UUID | FK to the administrator who changed the team. |
| `actor_name` | TEXT | Actor display-name snapshot. |
| `action` | TEXT | created, updated, member_added or member_removed. |
| `details` | JSONB | Before/after name and active status, or member ID and name snapshot. |
| `occurred_at` | TIMESTAMPTZ | Server-generated event time. |

### `account_audit_log` (migration 0023)

Separate account access history, independent of ticket audit. The admin change function inserts the audit in the same transaction as the user update. No direct application-role table privileges; owner-only FORCE RLS policy and checked history function.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, generated by PostgreSQL. |
| `actor_id` | UUID (nullable from 0027) | FK to `users.id`, administrator making the change. NULL only for the one-time database-owner bootstrap. |
| `actor_name` | TEXT | Administrator display-name snapshot. |
| `target_id` | UUID | FK to `users.id`, account being changed. |
| `target_name` | TEXT | Target display-name snapshot. |
| `changed_fields` | JSONB | Actual changed role/active fields with before/after values. |
| `occurred_at` | TIMESTAMPTZ | Server statement time, used with ID for history order. |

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

### `deadline_reminders`

Records delivery of a resolution reminder to an assigned agent. The composite PK prevents duplicate reminders for a ticket cycle. [Migration 0012](api/migrations/versions/0012_deadline_reminders.py).

| Column | PostgreSQL type | What it does |
|---|---|---|
| `ticket_id` | UUID | Composite PK; FK to `tickets.id`. |
| `cycle_no` | INTEGER | Composite PK; positive resolution-cycle number. |
| `recipient_id` | UUID | FK to `users.id`; agent receiving the reminder. |
| `due_at` | TIMESTAMPTZ | Deadline captured at reminder creation. |
| `created_at` | TIMESTAMPTZ | Time recorded; defaults to statement timestamp. |

### `deadline_escalations`

Records an overdue ticket cycle for admin review. A closure removes the active escalation from the queue but preserves the record. [Migration 0014](api/migrations/versions/0014_deadline_escalations.py).

| Column | PostgreSQL type | What it does |
|---|---|---|
| `ticket_id` | UUID | Composite PK; FK to `tickets.id`. |
| `cycle_no` | INTEGER | Composite PK; positive resolution-cycle number. |
| `due_at` | TIMESTAMPTZ | Missed deadline at escalation. |
| `created_at` | TIMESTAMPTZ | Time the escalation was recorded; defaults to statement timestamp. |

### `ticket_history_events`

Public history of resolution and reopening actions. [Migration 0015](api/migrations/versions/0015_public_ticket_history.py).

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, generated by PostgreSQL. |
| `ticket_id` | UUID | FK to `tickets.id`. |
| `kind` | TEXT | Either `resolved` or `reopened`. |
| `actor_name` | TEXT | Display-name snapshot at the time of the event (older events backfilled). |
| `occurred_at` | TIMESTAMPTZ | When the action occurred. |
| `resolution_id` | UUID | Optional, unique FK to `resolutions.id`; required for resolved events and absent for reopened events. |

### `ticket_comments`

Append-only public replies attached to a ticket. The author and role labels are captured when posted. Private staff notes use a separate table below.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, server-generated. |
| `ticket_id` | UUID | FK to tickets.id. |
| `author_id` | UUID | FK to users.id, derived from authenticated identity. |
| `author_name` | TEXT | Snapshot of the author's display name. |
| `author_role` | TEXT | Role snapshot: requester, agent or admin. |
| `request_id` | UUID | Retry key, unique with ticket_id and author_id. |
| `body` | TEXT | Nonblank public reply, 1–5000 characters. |
| `created_at` | TIMESTAMPTZ | Server-generated timestamp. |

The recent-comments index orders by ticket_id, created_at descending, and ID descending. RLS grants only scoped reads of the public fields to helpdesk_app. The owner-controlled `add_public_ticket_comment(uuid, uuid, text)` function verifies the actual active account, locks the authorized parent ticket, checks working state and retry key, derives author metadata, and inserts a reply. No direct app-role INSERT, UPDATE or DELETE grant. Ticket state and version are not modified.

### `ticket_internal_notes`

Staff-only append-only notes, kept physically separate from public replies to prevent accidental inclusion in requester-facing queries.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK, generated by the database. |
| `ticket_id` | UUID | FK to tickets.id; parent access determines note scope. |
| `author_id` | UUID | FK to users.id; derived from verified identity. |
| `author_name` | TEXT | Snapshot of the staff author's display name. |
| `author_role` | TEXT | Agent or admin only; captured when added. |
| `request_id` | UUID | Safe retry key; unique per ticket and author. |
| `body` | TEXT | Nonblank staff-only text, 1–5000 characters. |
| `created_at` | TIMESTAMPTZ | Database-generated timestamp. |

The RLS policy requires an active matching staff role and a visible non-archived parent. The app role can select only public-to-staff response columns; direct mutations are denied. `add_internal_ticket_note(uuid, uuid, text)` repeats the role/scope checks, uses the migration 0019 parent lock, blocks new writes to Closed tickets, and preserves identical retries. Neither public replies nor ticket lifecycle timestamps/version are changed. No notes are copied into search, Excel, public details, notifications or audit payloads.

### `ticket_attachments` (migration 0021)

Public ticket evidence metadata. Local file bytes are stored separately under a generated UUID object key, never under the original filename.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `id` | UUID | PK; generated ID and private object key. |
| `ticket_id` | UUID | FK to tickets.id; parent access controls visibility. |
| `uploaded_by` | UUID | FK to users.id; server-derived identity. |
| `uploader_name` | TEXT | Snapshot of uploader display name. |
| `request_id` | UUID | Retry key unique per ticket and uploader. |
| `file_name` | TEXT | Original display filename, 1–180 characters; no path separators or controls. |
| `content_type` | TEXT | Screened PNG, JPEG or PDF MIME type. |
| `size_bytes` | BIGINT | Byte length, 1–5,242,880. |
| `sha256` | TEXT | 64-character hex digest for integrity verification and retry comparison. |
| `created_at` | TIMESTAMPTZ | Server timestamp. |

RLS scopes reads to an active account and visible non-archived ticket. The restricted runtime role cannot directly insert, update or delete evidence. An owner-controlled writer locks the parent, checks role, scope and working status, and handles equivalent retries. The API writes bytes before metadata commit, and verifies size and digest again on download. Production quarantine and scanning state are not implemented yet.

### `alembic_version`

Alembic-generated migration metadata, not an application entity.

| Column | PostgreSQL type | What it does |
|---|---|---|
| `version_num` | VARCHAR(32) | PK; revision currently applied to this database. |

## Database functions

| Function | Purpose |
|---|---|
| `capture_ticket_submission()` | Captures the original JSONB submission before insert for safe retry comparison. |
| `check_agent_ticket_transition()` | Enforces permitted staff transitions and version increments. |
| `check_ticket_cycle_change()` | Protects resolution cycle changes and reopening rules. |
| `check_ticket_followup()` | Ensures the linked original is an eligible closed ticket owned by the requester. |
| `set_ticket_priority_deadline()` | Sets the SLA start and calculates deadlines when priority changes. |
| `run_scheduled_deadline_reminders()` | Creates qualifying assigned-agent reminders once per cycle. |
| `run_scheduled_deadline_escalations()` | Records qualifying overdue cycles, including unassigned tickets. |
| `publish_ticket_history()` | Publishes public resolution history on resolution inserts and reopening history on matching audit inserts. |
| `capture_audit_actor_name()` | Snapshots the actor's display name for new audit entries. |
| `add_ticket_attachment(uuid, uuid, text, text, bigint, text)` | Records scoped attachment metadata, rejects closed-ticket writes and conflicting retry keys. |
| `list_ticket_people_options()` | Returns distinct requester and assignee IDs and display names from tickets visible to an active caller. Uses a restricted security-definer function with function-local RLS scope and explicit role/ownership checks; direct user-name SELECT remains denied. |
| `list_assignment_agents()` | Returns only active agent UUIDs and names to a verified active admin. |
| `admin_assign_ticket(uuid, integer, uuid)` | Locks the ticket and active accounts, checks version and working status, updates assignee/version/timestamp and writes the assignment audit atomically. Same-agent requests at the current version do not write. |

Migration 0022 adds no tables or columns. It adds two narrowly granted security-definer functions and owner-only ticket/audit policies; there is no new direct application-role user-directory or assignment write grant. Audit actions `ticket_assigned` and `ticket_reassigned` capture old/new assignee IDs and names in the existing JSONB `changed_fields`. The existing SLA and routing fields are unchanged.

### Account management functions

| Function | Purpose |
|---|---|
| `require_account_admin()` | Internal helper verifies the transaction identity is a real active admin; no app-role execution grant. |
| `list_admin_accounts(integer, text)` | Admin-only directory with literal name search, 25 rows plus lookahead; safe projection of ID, display name, role, active flag and version. |
| `admin_change_account(uuid, integer, text, boolean)` | Serializes access changes, locks admins and target, rechecks actor, rejects stale version and removal of the last active admin. Writes real changes and audit atomically. |
| `list_account_audit(uuid, integer)` | Admin-only per-account history, 25 rows plus lookahead. |

Migration 0023 retains existing identities, tickets, assignments, memberships and ticket audit; no direct users UPDATE or unscoped directory read grant. Account history is indexed by target and descending timestamp/ID.

### Team management functions (migration 0024)

| Function | Purpose |
|---|---|
| `list_admin_teams(integer,text)` | Admin-only literal team search; 25 rows plus lookahead. |
| `list_admin_team_members(uuid,integer)` | Admin-only roster, including dormant membership, with pagination. |
| `list_team_audit(uuid,integer)` | Admin-only paginated team audit. |
| `admin_save_team(uuid,integer,text,boolean)` | Create with null ID/version or version-check rename/status; reject duplicate names and deactivation while active categories route here. |
| `admin_change_team_member(uuid,integer,uuid,boolean)` | Version-check add/remove; new membership requires an active agent and active team. Real changes increment team version and append audit. |

All functions verify an active admin. Writes share the account-management transaction lock and lock the team/actor; membership writes also lock the target account. Restricted app role has no direct new table write grants. Existing tickets, direct assignments and category routing remain unchanged. Inactive teams retain historical membership scope; deactivation blocks new routing, not existing ticket access.

### Category management functions (migration 0025)

| Function | Purpose |
|---|---|
| `list_admin_categories(integer,text)` | Admin-only literal name search and paginated category directory, including inactive routing labels. |
| `list_category_routing_teams()` | Active team options for admins. |
| `list_category_audit(uuid,integer)` | Admin-only per-category audit page. |
| `admin_save_category(uuid,integer,text,uuid,boolean)` | Create or version-check edit; verify active destination on new routing or activation, update and audit atomically, without rewriting tickets. |

All writes share the account/team advisory lock. Active category routes cannot be assigned to inactive teams. Inactive categories may retain their existing inactive team. Existing tickets preserve their category ID, team, assignment and workflow version; new submissions resolve the current route. Category labels are current names, not historical snapshots on tickets.

## Access and indexing

The API uses restricted `helpdesk_app` credentials; migrations use `helpdesk_owner`. The API sets transaction-local identity and role. RLS protects ticket rows, team memberships, accounts and protected workflow records. Audit reads are admin-only; public history follows ticket visibility. The ticket queue excludes archived rows. See [permission matrix](docs/permissions.md) and [RLS checks](docs/rls.md).

The base schema indexes team membership by user/team, and active ticket rows by requester, routing team or assignee, then updated time and ID. Later migrations index workflow history and reminders. Unique constraints also protect identity, retry keys and per-cycle records.

## Inspect the live database

From a private psql session in the local database:

```sql
SELECT table_name, column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY table_name, ordinal_position;

SELECT version_num FROM alembic_version;
```

Use a database account allowed to inspect the schema, without exposing its password. The table definition command `\d+ public.tickets` includes indexes and constraints. These queries are read-only. This document is based on the migrations, not a new inspection of the live database.

### Entra identity mapping (migration 0026)

`resolve_entra_account(tenant UUID, oid UUID, name TEXT)` returns account ID, database role and active flag. Restricted app-role execution; SECURITY DEFINER with fixed search path and serialized provisioning. Inserts a requester only for a new tenant/object ID pair; returning accounts are unchanged. A mixed-tenant users table is rejected (P0261). No new tables or columns. The API must verify the token before invoking it. The isolated local database is named helpdesk_entra_dev, uses the same schema and restricted runtime role, and starts with only the Network/Hardware teams and Networking/Hardware categories. The first verified requester is provisioned on sign-in, rather than seeded. Student confirmed first sign-in, ticket creation and sign-out/sign-in. No additional application tables are introduced; the existing demo database remains separate.

### First Entra administrator bootstrap (migration 0027)

`bootstrap_first_entra_admin(tenant UUID, oid UUID)` is a SECURITY INVOKER owner-only function, guarded to the local helpdesk_entra_dev database, owner session, read-committed isolation, and exact already-provisioned active requester. It uses the shared advisory lock, rejects mixed tenants and any existing administrator or previous bootstrap marker, increments account_version and writes the audit in the same transaction. No runtime role or PUBLIC execution, no HTTP endpoint, and no new table. The bootstrap event has NULL actor_id and the fixed actor label Database owner bootstrap, with an exact requester-to-admin role change. A partial unique index permits only one owner bootstrap audit row. Downgrade refuses to remove historical bootstrap evidence.

### Reversible ticket archive (migration 0028; student-accepted in demo)

Reuses `tickets.deleted_at` and `audit_log`. A partial index, `ix_tickets_archived_recent`, supports the separate archive list ordered by archive time and ID. The regular ticket read policy continues excluding archived rows for all roles. Owner-only, transaction-scoped policies allow the two restricted SECURITY DEFINER functions to list and change archive state. `list_archived_tickets(integer)` verifies active admin identity and returns a bounded page with the most recent archive actor's saved display name. `admin_change_ticket_archive(uuid, integer, boolean)` locks the admin and ticket, checks the version, sets or clears the timestamp, increments the version, updates the modification timestamp and inserts an audit event atomically. New archives require Closed status. No hard deletion, new lifecycle status, or direct table privileges are introduced. Downgrade refuses to proceed with archived records remaining.

### Current operational counts (Phase 6.7; student-accepted in demo)

No new schema or mutation is required. A read-only query under the normal restricted runtime role and existing ticket RLS computes conditional counts directly from non-archived tickets. SQL `COUNT(*) FILTER (WHERE ...)` produces disjoint status and priority buckets in one snapshot; overdue reuses the existing shared queue predicate and overlaps working statuses. An as-of timestamp comes from the transaction clock. No duplicated stored counters or new grants.
