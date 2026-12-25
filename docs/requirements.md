# HelpDesk Lite | Campus IT ticket requirements

Living product requirements. The original sprint decisions are retained below; later decisions extend them. For implementation status and verification, see the [README](../README.md) and [learning log](../LEARNING_LOG.md).

## Report a broken printer

Maya opens New ticket and enters “Printer in Lab 204 is offline”, “The display says offline even after a restart”, Hardware and “I can work around it”. She submits once. The confirmation shows the ticket ID, Open status, Hardware queue and priority “Awaiting triage”. The ticket appears in My tickets after refresh.

| When | Expected result |
|---|---|
| Maya submits valid fields | Create one ticket with Maya as requester. Route to the active category’s team. Leave the agent unassigned. |
| Title or description contains only spaces | Show an error beside the field. Keep the other values. Save nothing. |
| Trimmed title exceeds 120 characters or description exceeds 5,000 | Reject the input in both the form and API. Accept values exactly at the limit. |
| The category becomes inactive while the form is open | Keep the draft and ask Maya to select an active category. Save nothing. |
| Maya double-clicks Submit | Disable repeat submission while saving. Reuse the same request ID for retries and return the original ticket for an identical retry by Maya. |
| Leo searches for the ticket or opens its URL | Return no matching rows or counts, omit it from Excel and return 404 on direct access. |

## Proposed permissions

See the [permission matrix](permissions.md) for role, ownership and ticket state checks. Proposed rules are marked for review.

## Review targets

- **Accessibility** Complete submission and correction using only a keyboard. Move focus to the first invalid field and announce success.
- **Performance** With 1,000 fictional tickets, measure 20 warm list requests for 25 rows locally. Aim for at least 19 under one second. Record machine and timings.
- **Isolation** Repeat the backlog visibility checks for list, details, search, counts, export and files. Zero unauthorized records may appear.
- **Recovery** Simulate losing the response after a successful save. A retry must show the same ID and leave exactly one ticket.

## Decision 1 | Students report impact and agents set priority

Impact describes how the issue affects the student. Priority tells staff which tickets to handle first. A student may be blocked at one printer while a campus outage needs attention first.

### Proposed triage rules

Ask “How does this affect your work?” Require one answer with no preselection.

| Student answer | API impact |
|---|---|
| I can keep working normally | minor |
| I can work around it | workaround |
| I cannot continue my work | blocked |

Show impact in the queue. All three answers start with priority unset, displayed as “Awaiting triage”. This is a priority label, not a ticket status. An authorized agent or admin chooses Low, Normal or High after review.

### Acceptance checks

- Missing or unknown impact and any priority field on creation return 422 without saving a ticket.
- A requester trying to change priority on their own ticket receives 403. An out-of-scope agent receives 404. Neither attempt changes the record.
- Jo sets Maya’s ticket to Normal. The original impact stays visible, the ticket leaves the Awaiting triage filter, and history records the actor, time and old and new priority.

## Decision 2 | Close immediately on resolution

Open → In progress → Closed

The assigned agent enters a public explanation and selects **Resolve and close**. The ticket closes immediately without requester confirmation or a waiting period. The requester can read the resolution and receives alerts through their enabled channels. There is no separate Resolved status.

### Acceptance checks

- Jo closes T1. Maya sees Closed and the public explanation, while the private diagnosis stays hidden.
- A blank explanation returns 422. T1 stays In progress and no notification is sent.
- A stale retry returns 409 and creates no duplicate closure event. Notification delivery retries do not change the ticket status.

## Decision 3 | Seven days to reopen

If the issue persists, the original requester can reopen the same ticket within seven days of its latest closure. After the deadline, the requester must create a new ticket linked to the closed one.

### Proposed implementation details

Use 168 elapsed hours from the latest closure. Before the deadline, show **Reopen ticket**. At or after the deadline, show **Create linked follow-up**. Display the deadline in local time and enforce it on the server in UTC.

Reopening returns the ticket to Open with its ID, conversation and past resolutions intact. Each new closure starts a fresh window. A follow-up starts Open with its own ID and priority awaiting triage. Leave the original closed and keep private notes out of the new ticket.

### Acceptance checks

- At 167 hours and 59 minutes, Maya can reopen T1. A duplicate submission creates no second transition.
- At exactly 168 hours and later, reopening fails and Maya can submit a linked follow-up. A stale page offers the follow-up action after the server rejects reopening.
- Leo cannot reopen Maya’s ticket or link a follow-up to it, even with its exact ID.
- If T1 is reopened and closed again, the next deadline uses the second closure. Both resolutions remain in history.

## Decision 4 | Route by category, then claim or assign

The server routes new tickets to the team responsible for the selected category. The ticket stays Open and unassigned until a team agent claims it or an admin selects an active agent. Claiming and starting work are separate steps.

### Acceptance checks

- Maya selects Hardware. T1 appears in the Hardware queue without an assignee. Maya cannot override the team or assignee.
- Jo can claim T1 for herself. Kim from Network cannot claim it. Jo cannot assign T1 to a colleague.
- If two Hardware agents claim T1 simultaneously, exactly one succeeds. The other sees a conflict and refreshes the current owner. History shows one successful claim.
- Ari can assign or reassign a ticket to an active agent. A stale claim cannot overwrite Ari’s assignment.

## Decision 5 | Personal notification preferences

Each user controls in-app and email alerts independently for each event. Offer both, either or neither. Disabling alerts leaves ticket history and access unchanged.

### Proposed defaults and rollout

Start with in-app alerts enabled and email off. Add email through a local test inbox before connecting a delivery provider. Put preferences under Settings → Notifications and save changes across sessions.

| Event | Proposed recipient |
|---|---|
| Ticket closed | Requester |
| Ticket reopened | Assigned agent, if any |
| Assignment changed | Newly assigned agent |
| Public reply | Requester and assigned agent, excluding the author |
| Resolution reminder | Assigned agent, or active routing team agents if unassigned |
| Overdue escalation | Active admins |

### Acceptance checks

- Maya enables both channels for closures and only in-app for replies. A public reply produces one in-app alert. Closing the ticket produces one in-app alert and one email.
- Maya switches both closure channels off. After signing in again, her choices persist. The next closure remains visible on the ticket without sending alerts.
- Leo cannot read or change Maya’s preferences or notifications. Internal notes trigger no alerts.
- A failed email leaves the ticket closed and the in-app alert intact. Retrying email does not duplicate the in-app alert.

## Decision 6 | Resolution deadlines and escalation

Priority determines the resolution deadline. Remind support staff before the deadline and escalate overdue tickets to admins automatically. Show overdue tickets in the admin dashboard even when personal alerts are off.

### Proposed timing for the student project

| Priority | Resolve within | Remind after |
|---|---|---|
| High | 4 hours | 3 hours |
| Normal | 24 hours | 18 hours |
| Low | 72 hours | 54 hours |

Count elapsed time, including nights and weekends. Start when staff first set priority. Until then show Awaiting triage with no deadline. Reassignment does not restart the clock. Changing priority recalculates from the original start. Preserve past escalations in history.

Closing stops alerts. Reopening starts a fresh resolution cycle with the existing priority. The seven-day window for requesting a reopening is independent of this clock.

### Acceptance checks

- A High ticket triaged at 09:00 shows a reminder at 12:00 and is due at 13:00. Reassignment at 11:00 leaves both times unchanged.
- Closing at or before 13:00 meets the target. If still open at 13:00, it appears as Overdue and enters the admin escalation queue. Repeated scans create no duplicate events.
- If a priority change makes the ticket overdue, skip the reminder and escalate. Never send a pending reminder for a closed ticket.
- A reopened ticket can trigger a new reminder and escalation without erasing earlier results.

## Decision 7 | Customizable dashboards and downloadable reports

Admins can explore ticket trends, status counts, category breakdowns, agent performance, SLA compliance and average resolution time. Keep the existing ticket export separate from analytical reports.

### Proposed first version

- Filter by date range, team and category. Select a chart segment to narrow results. Show active filters, a clear action and accessible data tables.
- Let each admin show, hide, reorder and reset predefined widgets. Save the layout across sessions without changing another admin’s view.
- Download the visible metrics and chart data as an Excel workbook with filters and generation time. Exclude ticket text, internal notes and requester details.

### Metric definitions

Count non-archived tickets created in the selected period once for intake trends, current status and category totals. For resolution metrics, count each cycle closed in the period, including repeat closures after reopening. Label these different date bases on screen and in the report.

Measure elapsed time from creation or reopening to closure, including time awaiting triage. Average across closed cycles. SLA compliance is the percentage of closed cycles with a deadline that closed on or before it. Show the denominator and report cycles without deadlines separately. Attribute closure count, mean duration and compliance to the assigned agent at closure, with a separate unassigned group.

### Acceptance checks

- Two cycles closed in 2 and 6 hours against 4-hour deadlines yield a 4-hour average and 50% compliance (1 of 2). With no eligible cycles, show N/A.
- Filtering to Hardware updates every widget and the workbook. Resetting a layout restores defaults only for the signed-in admin.
- A requester or agent calling the analytics, layout or report endpoints directly receives 403.

## Decision 8 | Microsoft sign-in and local test accounts

Use Microsoft Entra ID for school sign-in. Only local development may offer a clearly labeled picker for fictional accounts. Both paths load the active user, role and team memberships from the database and enforce the same API permissions and PostgreSQL row-level security.

### Acceptance checks

- With local simulation off, the picker and its API route are absent. Staging and production refuse to start if simulation is enabled.
- In local simulation, switch from admin Ari to requester Maya. Clear cached results and selections. Maya sees only T1 and cannot open admin analytics. Switch to Leo and confirm T1 disappears from search and export.
- Switching to Jo shows the agent queue. A disabled test account gets 403. Supplying a role in the request cannot change permissions.
- Verify Microsoft token validation separately. Local account tests do not prove real sign-in works.

## Decision 9 | Automatic registration for an approved organization

On first Microsoft sign-in, eligible users from the approved school organization get one active Requester account. Returning users retain their assigned role. Only admins may promote, demote, deactivate or reactivate accounts. Deactivation preserves tickets and audit history.

### Proposed setup

Start with one configured school tenant. Confirm whether guest accounts qualify before deployment. For the initial admin, a deployment operator explicitly promotes one verified, already registered account through a one-time setup command. Signing in first grants no special privileges.

### Acceptance checks

- Two simultaneous first sign-ins for the same eligible identity create one Requester account. A supplied role cannot elevate it.
- An identity outside the approved organization receives no account or ticket access.
- Ari promotes Maya to Agent. Her next API request reflects the change, including after she signs in again. Leo cannot change his own role.
- After deactivation, Maya’s next request returns 403 even with a valid token. Signing in again neither creates a duplicate nor restores access. An admin can reactivate the original account.
- Record the actor, time and changed fields for every role or active-status change. Prevent removal of the last active admin.

## Decision 10 | Responsive interface and personal display settings

Give every role collapsible navigation, summary cards, interactive ticket lists and light and dark themes. Selecting a card filters the list to the same authorized tickets. Keep organization-wide analytics and widget customization exclusive to admins.

### Proposed defaults

Under Settings → Appearance, offer System (default), Light and Dark themes, comfortable (default) or compact table spacing, and a remembered desktop sidebar state. Start expanded on desktop. Use a closed navigation drawer on phones regardless of the desktop preference. Keep transitions subtle and respect reduced motion.

### Acceptance checks

- Maya chooses Dark and compact spacing. Signing in again restores both. Leo sees his own settings on the same device. Reset restores only Maya’s display defaults without changing notification settings.
- In System mode, changing the device theme updates the app. An explicit theme remains unchanged. Both themes keep keyboard focus and status labels visible.
- At 375 and 1280 pixels wide, users can search, filter, open and submit tickets without page-level horizontal scrolling. Resizing preserves the current filter and unsaved draft.
- Keyboard users can open the drawer, navigate it and press Escape to return focus to its trigger. Reduced motion disables nonessential transitions.

**Phase 7.6 baseline (automated Chromium acceptance passed locally):** Existing native demo screens should reflow at 320, 390 and 768 CSS pixels without page-level horizontal scrolling; wide data tables may scroll inside a named keyboard-focusable region. Sign-in, queue, new ticket, ticket details, staff notes and admin directory are targeted for automated axe-core A/AA scans and keyboard checks. Manual screen-reader, zoom, contrast, and cross-browser testing remain required; theme preferences, navigation drawer and saved display settings remain planned. See [accessibility guide](accessibility.md).

## Decision 10 | Queue search, filters, sort and saved links (accepted locally)

- Search by case-insensitive literal title/description text or exact complete ticket UUID. Apply text changes after a short debounce; clearing text restores the filtered queue automatically.
- Combine status, priority (including Awaiting triage), overdue, team, category, requester, assignee (including Unassigned), and last-updated date bounds with AND. The date range uses UTC and includes the entire end date. People/team/category options come only from authorized tickets, not the global directory.
- Show total matching tickets above the grid and pagination counts below. Sort across all authorized matching rows before pagination. Support both directions for updated time, title, priority and status. Default newest updated first; awaiting triage sorts last in either priority direction, and ID breaks ties.
- Excel includes all matching pages in the same order and no out-of-scope records. Search and filters reset to page one on change.
- Applied search, filters, sort and page are saved in the URL. Refresh or a copied link restores them after independent sign-in. Never serialize authentication tokens. Switching accounts clears the URL; invalid values fall back to defaults. Search text itself is visible in the URL.

### Acceptance checks

- Combine filters, validate same-day and open-ended date ranges, compare count and grid IDs with the workbook, and verify requester/agent/admin scope.
- Refresh and open a copied URL with the same account; verify settings and results. Open as a different account; its own permissions govern results. Clear filters and switch accounts and verify reset behavior.

## Decision 11 | Public ticket replies (Phase 5; accepted locally)

- Requesters can read and reply to their own tickets; agents can read and reply within team or direct-assignment scope; admins can read and reply on all non-archived tickets. New replies require Open or In progress status. Closed conversations remain readable; reopening permits new replies.
- A reply is append-only plain text, 1–5,000 characters after trimming; reject blank and forbidden fields. Identity, display name, role, timestamp and reply ID come from the server/database. Display newest replies first, with pagination and refresh.
- A submission request UUID allows safe retry of identical text on the same ticket by the same author; a changed body with that key conflicts. Sending a reply does not change ticket lifecycle version, status, SLA, or last-updated timestamp.
- Recheck authorization and working state under the parent ticket lock before writing. Prevent direct app-role mutation of comment rows. Hidden or archived tickets return 404; new replies to visible closed tickets return 409. Keep text as plain text, not executable markup.
- Staff-only notes, notifications for replies, and attachments are subsequent work, not part of this public-only slice. Do not add private text to public search or Excel.

### Acceptance checks

- Maya and Jo exchange replies on a Maya Hardware ticket. Ari can read and post; Leo cannot read or post there. Jo cannot access unrelated Leo Network tickets solely because she is an agent.
- The author label, role and timestamp are server-generated. Reject blank/oversized text and attempts to forge author or internal visibility. Repeating the same submission returns the existing reply; changing the body with the same key returns 409.
- Resolve the ticket and verify the conversation is preserved and new replies rejected. Reopening restores the composer. Test direct PostgreSQL permissions and HTTP authorization in addition to browser behavior.


## Decision 12 | Staff-only internal notes (Phase 5; accepted locally)

- Agents may read and add notes on tickets in their team or directly assigned to them; admins may do so on all non-archived tickets. Requesters cannot read or add internal notes, even on their own tickets. Unauthorized staff receive 404 for hidden tickets; requesters receive 403 from note endpoints.
- Display an unmistakably labeled staff-only conversation and composer separately from public replies. Append plain text 1–5000 characters, with server-derived author name, role and timestamp and a retry UUID. Closed conversations are readable by authorized staff but reject new notes; reopening restores posting permissions.
- Persist notes independently of public replies. Enforce scope in the database and API, restrict app-role mutations to the checked writer, and avoid caching successful note responses. Notes must not appear in public ticket details, public replies, search results, Excel exports or notifications. Posting does not change ticket SLA, version or status.

### Acceptance checks

- Jo adds a note to a Maya Hardware ticket; Ari can read and add private notes. Jo cannot read or post on unrelated Network tickets; direct assignment permits cross-team access.
- Maya sees the public conversation but no note composer, note text or count. Direct GET/POST to internal-notes returns 403; direct restricted-role SQL returns zero notes and denies note writes.
- Search for a unique string occurring only in a private note: no matching tickets or Excel rows. Verify public replies and ticket details contain no private text.
- Reuse the same staff submission UUID for identical text and verify one row; changed text returns 409. Closed tickets retain private history without permitting new notes. No active notifications are generated.

## Decision 13 | Local public ticket evidence (accepted locally)

- A requester, in-scope agent or admin can upload evidence to an authorized Open or In progress ticket. Closed tickets retain readable evidence but accept no new uploads.
- Accept PNG, JPEG and PDF up to 5 MiB per file; reject empty, oversized, unsupported and mismatched-format files. Store metadata in PostgreSQL and bytes outside the public web directory. Use only synthetic files for local testing.
- Download requires a fresh authenticated request and parent/attachment authorization; hidden evidence returns 404. Never expose a local storage path. Do not include filenames or file content in queue search, Excel or notifications.
- Local API-mediated uploads are a development adaptation; production must use private Blob storage, quarantine, scanning, quotas and lifecycle cleanup (see ADR 0003).

### Acceptance checks (student-confirmed December 22, 2026)

- PNG/JPEG/PDF uploads, refresh persistence and authorized downloads; rejection of oversized or unsupported files.
- Jo and Ari can access in-scope evidence; Leo cannot access Maya's evidence, including direct Swagger requests.
- Closed tickets retain downloads and reject uploads; evidence filenames are excluded from global search and Excel.
- Migration 0021 applied and the restricted-role PostgreSQL lab completed successfully with rollback. Production scanning and private Blob storage remain pending.

## Decision 14 | Admin assignment and reassignment (Phase 6; accepted locally)

- Ari can select an active support agent in the admin queue ticket details. Open or In progress tickets are eligible, even if the agent belongs to a different team. The routed team, status, priority, SLA and resolution cycle remain unchanged. Closed and archived tickets are not eligible.
- The directory contains only active agents, not requesters or admins. A real change is atomic, advances the ticket version and records actor, previous/new agent IDs and names. Stale versions conflict; selecting the current agent at the current version is a no-op.
- The recipient gains direct-assignment access immediately; the former recipient loses it unless another existing access rule applies (e.g. team membership). Agent self-claim remains separate. Requesters and agents cannot use admin assignment endpoints.
- Test with Jo (Hardware), Kim (Network) and Ari (admin), including direct SQL denial, two-version conflicts, reassignment during work, SLA preservation and audit review. Assignment notifications, transfer of already-issued reminder records, unassignment and team routing changes are outside this slice.

**Acceptance checkpoint (December 22, 2026):** The student reported completing testing following the migration, seed, rollback lab and browser checklist. Automated backend and frontend checks passed; no production identity or notification delivery is implied.

## Decision 15 | Manage registered account access (Phase 6.2; student-confirmed local acceptance)

- Active admins can search and page registered accounts by display name, review role and active status, and explicitly confirm a version-checked role or activation change. Account creation uses automatic verified Entra provisioning in the opt-in development mode; initial admin bootstrap is still pending. No identity fields, deletion, or arbitrary profile editing.
- Apply changes on the next authenticated request, even with previously generated local tokens. Preserve all historical tickets, assignments, membership and audit data. Staff who lose access cannot work those tickets; an admin can reassign unfinished work. Existing team membership stays dormant for non-agent roles, and is reused if the account becomes an agent again.
- Keep the last active admin protected against concurrent access changes; only actual changed fields appear in an independent account audit with actor/target snapshots and timestamp. Stale writes conflict and no-op saves do not produce duplicates. An admin can change their own access only if another active admin remains; the UI then signs them out if they lose admin access.
- Acceptance: directory limited to active admins, promotion/demotion, disabled token denial and reactivation with original ID, stale version denial, history snapshots, both last-admin denial paths, and direct database privilege denial. Run the rollback SQL lab before browser testing.

**Acceptance checkpoint (December 22, 2026):** The student reported completing testing following migration 0023, the rollback-only lab and browser acceptance instructions. Local account access management is accepted; production provisioning and team/category administration remain planned.

## Decision 16 | Manage teams and membership (Phase 6.3; student-confirmed local acceptance)

- Active admins can create, search, rename, activate and deactivate teams; names are unique case-insensitively. Do not hard-delete teams. Prevent deactivation while an active category routes there. Existing tickets and memberships remain intact even if inactive; category routing changes are a separate feature.
- Add only active agents to active teams. Remove any existing membership, including dormant memberships. A membership change affects team-based visibility on the next request; direct ticket assignments and personal requester ownership are unchanged. Multiple memberships are allowed.
- Use a single team version for metadata and roster writes, checked before no-op detection. Record creation, real updates and membership additions/removals in a separate admin-only audit. No new direct write privileges for the app login.
- Acceptance: duplicate names, stale versions, forbidden access, active-category guard, dormant roster, team-scope addition/removal and preservation of direct assignment. Run rollback SQL lab and browser checklist before merging.

**Acceptance checkpoint (December 23, 2026):** Student confirmed migration 0024, rollback lab and browser acceptance. Category management is next.

## Decision 17 | Admin category management (Phase 6.4; student-confirmed local acceptance)

- Active admins can create, search, rename, reroute, deactivate and reactivate categories. Trimmed category names are case-insensitively unique. No hard deletion.
- Creation, activation and changes to the routing team require an active destination; an inactive category can retain its previous inactive team. Active categories prevent their teams from being deactivated.
- Routing changes apply to new submissions after saving. Existing ticket IDs, team routing, assignments, status, priority and SLA remain unchanged. Current category labels reflect renames even on older tickets. Historical configuration is in the separate audit. The requester form still lists only active categories with active teams.
- Use a category version and admin-only audit for each real creation/update; protect against stale writes, forged roles and direct table writes. Confirm changes in the UI. Reconcile category/team writes under the shared advisory lock.

**Acceptance checkpoint (December 23, 2026):** Student confirmed migration 0025, rollback-only category SQL lab, and browser tests passed. Entra identity is next.

## Decision 18 | Entra identity development (Phase 6.5; in progress)

- Use a dedicated development workforce tenant and separate database. Only eligible assigned members may sign in; no guests or real school data during testing.
- Validate delegated v2 API access tokens against configured tenant, API and browser IDs, scope, signature, timing and member status. Stable tenant/object ID maps to one database account. New accounts default to requester, and existing role and activation remain unchanged.
- Browser PKCE sign-in, in-memory application session and separate development API port are implemented. The student confirmed live requester sign-in, ticket creation and sign-out/sign-in in the separate database. First-admin bootstrap and its rollback lab passed student acceptance. Negative/access and renewal tests, the separate demo rollback lab and production readiness remain outstanding. See [setup](entra-development.md).

- First Entra administrator setup must occur out-of-band as the local schema owner, after the intended dedicated development member registers by verified sign-in. Exact tenant/object IDs, explicit operator confirmation, no existing admin or prior bootstrap, active requester only, version increment and atomic audit are required. No public endpoint, automatic promotion, directory admin role or runtime database role execution. Migration 0027 implements this design; migration, rollback lab, first promotion and audit view passed student-reported local acceptance.

## Decision 19 | Reversible ticket archive (Phase 6.6; student-accepted in demo)

- Active administrators can archive Closed tickets, not Open or In progress tickets. Archive is a reversible visibility operation, not a new workflow status or permanent deletion.
- All normal views, exports, direct details and related resources exclude archived tickets. An admin-only archive list shows title, ID, previous status, archived time and actor.
- Restore preserves status, routing, assignment, SLA, resolution cycles, replies, notes, attachments and linked records; only archive timestamp, version and updated timestamp change.
- Archive and restore lock and validate the ticket version, verify active admin identity at the database boundary and write an audit event with actor and timestamp in the same transaction. Invalid or stale state cannot silently succeed.
- Student-reported acceptance: migration 0028 in the local demo database, rollback-only lab, archive and restore as Ari, visibility denial for requesters/agents, audit history and preserved details passed. Live Entra acceptance remains separate.

## Decision 20 | Admin operational queue counts (Phase 6.7; student-accepted in demo)

- Display current overall counts for non-archived tickets: total, Open, In progress, Closed, Overdue, High, Normal, Low and Awaiting triage. Use the same deadline predicate as the ticket queue and include null priorities in Awaiting triage. Overdue overlaps working statuses; do not add it to the status total.
- Return all counts and an as-of timestamp from one read-only RLS-protected aggregate statement; no stored counter columns, new table or schema migration. Require an authenticated admin at the API.
- Count cards represent the whole queue, independent of active grid filters. Selecting a card replaces search, filters and pagination with the corresponding filter while retaining sort. A manual refresh reloads counts and queue; ticket mutations also refresh counts.
- Acceptance: total equals Open + In progress + Closed and independently High + Normal + Low + Awaiting triage; overdue does not exceed open + in-progress. Each card matches the corresponding filtered queue total across all pages at the same logical state; archive/restore and other ticket changes reconcile after refresh. Requester and agent direct endpoint calls return 403. Concurrent changes between requests may change totals.
- Full historical intake and resolution-cycle analytics, reports and customizable layouts remain separate from this current-state operational slice (Decision 7).
