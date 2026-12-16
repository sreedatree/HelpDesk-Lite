# HelpDesk Lite | PostgreSQL design

Design draft for [permission review](permissions.md). Start with **five tables** for the first queue. Add conversations, history and delivery as their stories arrive. Use Alembic for implementation after review.

## 1. Who owns a ticket?

Read the diagram from left to right within each relationship. Two bars mean exactly one, a circle means optional and the fork means many.

```mermaid
erDiagram
    users ||--o{ team_members : joins
    teams ||--o{ team_members : includes
    teams ||--o{ categories : handles
    categories ||--o{ tickets : classifies
    teams ||--o{ tickets : receives
    users ||--o{ tickets : requests
    users |o--o{ tickets : assigned
    tickets |o--o{ tickets : precedes
```

A **primary key** identifies a row. A **foreign key** points to a row in another table or the same table. For example, T3 stores Leo’s ID as requester and Jo’s ID as assignee. Both point to users. The cross-team assignment does not make Jo a Network member.

### Column guide

Unless stated otherwise, each table has an id UUID primary key. References use the target key’s type. A question mark means nullable. Store instants as timestamptz, flags as boolean and constrained labels as text with CHECK constraints.

| Table | Columns and relationships | Rule |
|---|---|---|
| users | tenant_id, entra_oid (UUIDs), display_name, verified_email?, role, is_active | Unique (tenant_id, entra_oid). Role is requester, agent or admin. Use synthetic IDs locally. |
| teams | name, is_active | Unique name. Deactivate instead of deleting history. |
| team_members | team_id → teams, user_id → users | Composite primary key (team_id, user_id), no separate id. One agent may join several teams. |
| categories | name, team_id → teams, is_active | Unique name. One routing team per category. |
| tickets | requester_id → users, assignee_id? → users, category_id → categories, team_id → teams, follow_up_of_id? → tickets | One requester, at most one assignee. Never link a ticket to itself. |

**Why keep a team on both category and ticket?** A category supplies the default routing team at creation. The ticket records the actual queue. Changing a category tomorrow should not silently transfer yesterday’s tickets.

### Ticket fields

| Purpose | Columns and rules |
|---|---|
| Submission | title (1–120 trimmed characters), description (1–5000), impact (minor, workaround, blocked), request_id UUID. Unique (requester_id, request_id) prevents duplicate submissions. Reject reuse with changed input. |
| Workflow | status (open, in_progress, closed), priority? (low, normal, high). Null priority means awaiting triage. Require an assignee for in_progress. |
| Timing | created_at, updated_at, closed_at?, deleted_at?, cycle_no integer starting at 1, cycle_started_at, sla_started_at?, due_at?. Only closed tickets have closed_at. Both SLA timestamps must be absent or due_at must follow sla_started_at with both present. |
| Editing and search | version integer starting at 1 for concurrent edits. search_vector tsvector for title and description only. Match exact ticket IDs separately. |

Validate active agents and category routing in the write transaction. A foreign key alone cannot check a person’s role. Allow a follow-up only to an existing eligible original with the same requester. Set the link on insert and never edit it.

## 2. What survives a reopening?

```mermaid
erDiagram
    tickets ||--o{ comments : contains
    tickets ||--o{ attachments : has
    tickets ||--o{ resolutions : records
    users ||--o{ comments : writes
    users ||--o{ attachments : uploads
    users ||--o{ resolutions : closes
    tickets |o--o{ audit_log : concerns
```

| Table | Columns and relationships | Rule |
|---|---|---|
| comments | ticket_id → tickets, author_id → users, body, is_internal, created_at | Requesters cannot see or create internal notes. |
| attachments | ticket_id → tickets, uploaded_by → users, blob_path, blob_version?, file_name, content_type, size_bytes bigint, state, created_at | Unique path. Store bytes in private Blob storage. Only verified files are downloadable. |
| resolutions | ticket_id → tickets, cycle_no, closed_by → users, assignee_id? → users, team_id → teams, category_id → categories, cycle_started_at, due_at?, closed_at, public_summary | Unique (ticket_id, cycle_no). Immutable snapshot for reporting. |
| audit_log | actor_id? → users, ticket_id? → tickets, entity_type, entity_key, action, changed_fields jsonb, occurred_at | Append only. Null actor indicates a system action. Store redacted changes, never tokens or message bodies. |

Closing writes a public resolution, updates the ticket, audits the change and creates an event together. Reopening before 168 hours increments cycle_no, resets the current start and SLA clock, and clears closed_at. The first resolution stays intact. At 168 hours or later create a new linked ticket with its own cycle 1. Keep archived rows for restoration and use restrictive foreign keys for historical references.

## 3. Who receives an alert?

```mermaid
erDiagram
    tickets ||--o{ ticket_events : emits
    ticket_events ||--o{ deliveries : generates
    users ||--o{ deliveries : receives
    users ||--o{ notification_preferences : configures
    users ||--o| display_settings : personalizes
```

| Table | Columns and relationships | Rule |
|---|---|---|
| ticket_events | ticket_id → tickets, cycle_no, event_type, occurrence_key, occurred_at, processed_at? | Unique occurrence_key. Use ticket, cycle and event type for SLA alerts. Include comment ID or assignment version for repeatable events. |
| deliveries | event_id → ticket_events, recipient_id → users, channel, state, attempts integer, next_attempt_at?, sent_at?, read_at? | Unique (event_id, recipient_id, channel). Sent in-app rows form the inbox. Email retries are independent. |
| notification_preferences | user_id → users, event_type, in_app, email | Composite primary key (user_id, event_type), no separate id. |
| display_settings | user_id → users, theme, density, sidebar_collapsed, dashboard_layout? jsonb | Primary key user_id. Only admins can set a layout. |

## 4. Index and access plan

- Start with tickets (requester_id, updated_at, id), (team_id, updated_at, id) and (assignee_id, updated_at, id) for non-archived rows. Add team_members (user_id, team_id) for membership lookup.
- Add comments (ticket_id, created_at), attachments (ticket_id), tickets (follow_up_of_id), and a GIN index on search_vector when those features land.
- For background work index active tickets by due_at, pending deliveries by next_attempt_at and inbox entries by recipient_id and sent_at. Measure with EXPLAIN ANALYZE on synthetic data before adding more.
- Apply RLS separately to each protected table. Resolve ticket access through owner, direct assignment, membership or admin role. Check child visibility through the parent plus internal-note rules. Never inherit access through a follow-up link. Restrict audit history to admins and personal settings to their owner. Use the [permission matrix](permissions.md) for write rules and negative tests.

## 5. Trace one example

T1 belongs to Maya, enters Hardware and starts unassigned. Jo claims it. Another claim using the old version must update zero rows. Jo closes it and creates resolution (T1, 1). Maya reopens it on day two. A second closure creates (T1, 2). The dashboard counts one incoming ticket and two completed cycles. Leo should see neither the ticket nor either resolution.

**Practice:** If Jo leaves Hardware but remains assigned to T3, which tickets can Jo see? Use the two separate paths from users to tickets in the first diagram.
