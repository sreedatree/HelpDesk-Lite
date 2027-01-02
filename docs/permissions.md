# HelpDesk Lite permission matrix

Sprint 2 design draft · Based on [product decisions](requirements.md) and [test accounts](backlog.md). These rules describe intended behavior. Enforcement tests come with the API and database.

## Who can see each ticket?

Each active account has one role. **Own** means the original requester. **Team** means a team the agent currently belongs to. **In scope** means team tickets plus tickets directly assigned to the agent, including cross-team assignments. **All** means all non-archived tickets, including Closed. **Working** means Open or In progress.

| Example | Maya (requester) | Leo (requester) | Jo (Hardware) | Kim (Network) | Ari (admin) |
|---|---|---|---|---|---|
| T1 · Maya, Hardware | Yes | No | Yes | No | Yes |
| T2 · Leo, Network | No | Yes | No | Yes | Yes |
| T3 · Leo, Network, assigned to Jo | No | Yes | Yes | Yes | Yes |
| Total visible | 1 | 2 | 2 | 2 | 3 |

On T3, Jo can resolve assigned work. Kim can see the team ticket but cannot take it from Jo. Direct assignment gives Jo no access to T2. Reassigning T3 to Kim removes Jo’s access on the next request.

## Actions by role

A dash means denied. Asterisks mark proposals below. Apply ticket visibility first, then the action and state checks. Deny unlisted actions by default.

| Action | Requester | Agent | Admin |
|---|---|---|---|
| Create a ticket with reported impact | For self | - | - |
| Read details, search, count, filter and export | Own | In scope | All |
| View public replies and download evidence | Own | In scope | All |
| Add public reply or upload evidence* | Own working | In scope, working | All working |
| Read internal notes | - | In scope | All |
| Add internal note* | - | In scope, working | All working |
| Set or change priority* | - | In scope, working | All working |
| Claim for self | - | Unassigned Open team ticket | - |
| Assign or reassign to active agent | - | - | All working |
| Start work* | - | Directly assigned Open ticket | Assigned Open ticket |
| Close with public resolution | - | Directly assigned In progress ticket | Any In progress ticket |
| Reopen before 168 hours | Own Closed | - | - |
| Create linked follow-up at or after 168 hours | Own Closed | - | - |
| Archive or restore | - | - | Archive Closed, restore archived |
| View audit history and overdue escalation queue | - | - | Yes |
| Manage users, roles, teams and categories | - | - | Yes, preserve last active admin |
| View active categories for ticket forms | Yes | Yes | Yes |
| Use analytics and download summary reports | - | - | Yes |
| Customize analytics layout | - | - | Own layout |
| View notifications and edit alert or display preferences | Own | Own | Own |

### Proposed rules to review

- Keep Closed tickets read-only for new replies, uploads, notes and priority changes. Reopening restores working permissions. This preserves the final resolution and SLA outcome.
- Require an assigned agent before starting work. Allow that agent or an admin to start it.
- Keep archived tickets out of regular results and block edits until restored. Give admins a separate archive list with enough metadata to identify the ticket.

## How to enforce and test the design

- **Identity** · The API checks the active account and loads roles and team membership on every request. A missing or invalid token returns 401. An inactive account receives 403. Never grant the first registrant admin rights.
- **Rows** · Use the restricted runtime role and transaction-local identity for PostgreSQL policies. Limit reads and writes separately. Require child rows to pass their parent ticket checks. A follow-up link grants no extra access. Scope notification and preference rows to the recipient or owner.
- **Actions** · Check role, allowed fields, current state and version on the server. Return 404 for hidden records, 403 for a forbidden action on a visible record and 409 for stale state. Keep assignment and reopening out of generic edits.
- **Outputs** · Use the same visible tickets for counts, pages and Excel. Exclude internal notes from exports, notifications and search. Recheck attachment access before issuing a download link. The background worker gets only the operations needed for delivery and escalation.

## Acceptance checks for the first database lab

1. Seed T1–T3. Assert the exact ID sets above using both SQL and HTTP. Repeat through one pooled connection after commit and rollback. Missing database identity must expose zero protected rows.
2. Ask Maya to fetch T2 by ID, its attachment and a linked follow-up. All return 404. Attempt to post a private note to T1 and expect 403. Confirm no new row.
3. Assign T3 to Kim. Jo now sees only T1, including in exports. A stale T3 link no longer works for Jo.
4. With a fresh Closed fixture, archive T1. Maya and Jo lose access. Ari can restore it. Confirm restoration preserves history.
5. Verify that Ari cannot read Maya’s personal notifications or edit her preferences. Deactivate Maya and retry her existing session.
6. At 167 hours and 59 minutes allow Maya to reopen her Closed T1. In a separate test at exactly 168 hours reject reopening and allow a linked follow-up.

Next, trace the ticket and comment policies in the [RLS design lab](rls.md).
