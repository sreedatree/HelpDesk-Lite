# Row-level security | Design lab

[Permission matrix](permissions.md) · [Database model](database.md) · [PostgreSQL lab](../tests/rls/lab.sql)

## Follow one request

FastAPI verifies identity, looks up the active account and starts the application transaction with a restricted database role. Bind the trusted account ID and role using transaction-local set_config calls before any ticket query. Never use a role supplied by the browser. End the transaction on success or failure before returning the connection to the pool.

For Jo, T1 matches Hardware membership and T3 matches direct assignment. T2 matches neither. For Maya, only the requester branch applies. Ari sees every non-archived ticket. A missing ID or unrecognized role matches nothing. The application must validate the account first. Session settings are trusted application input and do not authenticate a user.

The lab demonstrates SELECT policies for tickets, memberships and comments. The membership policy reads only its own row values, avoiding a dependency back to tickets. A comment requires a visible parent ticket. Internal comments additionally require staff access. Archived tickets stay out of the normal query even for admins.

## Run after PostgreSQL setup

Use a fresh disposable database with a setup account allowed to create roles and schemas. No application credentials or real data are required. From the repository root, after setting LAB_DATABASE_URL to that database, run:

```sh
psql -X "$LAB_DATABASE_URL" -f tests/rls/lab.sql
```

A successful run ends with DO and ROLLBACK. The setup creates a temporary lab schema and role inside the transaction. The assertions run under the restricted role. The transaction leaves no fixtures behind. T4 here is a separate archived test row.

## Production policy plan

The lab grants read access only. Port reviewed policies to Alembic migrations using qualified names and UUIDs. Use a separate migration owner and an application role without ownership or RLS bypass. Enable and force RLS on each protected table. Keep access denied until its grants and policies are in place.

| Data | Planned boundary |
|---|---|
| users, teams, categories, team_members | Resolve identity through a narrow account lookup. Limit ordinary users to their own profile, necessary routing labels and own memberships. Admin changes use audited operations. |
| tickets | Normal reads use the lab rule. Requester inserts must have their own ID, derived team, Open status and no assignee or priority. Use separate admin-only archive listing and restore operations. |
| comments, attachments | Check parent visibility. Require current author or uploader on insert. Reject internal requester notes. Verify file state and access again before download. |
| resolutions | Visible parent and public fields only. Append one snapshot per cycle through closure. |
| audit_log | Admin reads only. Trusted change operations append records. No ordinary edits or deletes. |
| ticket_events, deliveries | Only the worker processes pending events. Users read their own sent in-app deliveries. Recheck parent access before showing ticket details. |
| notification_preferences, display_settings | Require owner ID for both existing and proposed rows. Restrict dashboard layout changes to admins. |

## Why a read policy is insufficient

Kim can see T3 but only Jo is assigned to it. A broad update rule based on visibility would let Kim close Jo’s ticket. For updates, check the existing row with USING and the proposed result with WITH CHECK. Restrict writable columns and route claims, assignment, closure, reopening and restoration through dedicated operations that check state, actor and version. Test them with the [negative cases](permissions.md) before enabling writes.

The separate [pooled identity check](../api/scripts/check_pool_identity.py) runs
against the migrated, seeded disposable `helpdesk_lite` database as the
restricted `helpdesk_app` role in CI. It reuses a physical PostgreSQL backend
across requesters, an agent and an admin; checks empty identity and denied
ticket reads between transactions; exercises rollback and concurrent checkout;
and simulates a mistaken session-level admin setting. The engine resets
HelpDesk's identity and helper settings at pool checkout, since SQLAlchemy's
usual rollback does not clear session-level PostgreSQL settings. Run the script
only with a disposable local database using `DATABASE_URL` and
`python -m scripts.check_pool_identity` from `api/`. No fixture writes occur.

The check passed in [GitHub Actions run #15](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/52195165744)
on commit `bb67db6` alongside the seven other quality jobs.

Other integration checks include deactivation, cross-team reassignment,
exported results, file access and forbidden writes. The basic lab above does
not test those.

Reference: [PostgreSQL 18 row security policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html).

## Admin account management lab (migration 0023)

After applying migration 0023 to the dedicated local `helpdesk_lite` database, run `tests/rls/admin_accounts.sql` as `helpdesk_app` (see [API setup](../api/README.md)). The rollback-only lab expects the standard five fictional accounts with Ari as the sole active admin and Maya as an active requester. It checks forged-role denial, direct privilege boundaries, promotion and deactivation, stale versions, no-op audit, last-admin protection and allowed demotion with a second active admin. The transaction rolls back all account changes and history. Account functions independently check the caller against the real active account row.

## Admin team management lab (migration 0024)

Run `tests/rls/admin_teams.sql` as `helpdesk_app` against the dedicated development database after migration 0024. It verifies active-admin-only operations, direct privilege denial, duplicate name and stale version rejection, active-category guard, membership audit/no-op semantics and ticket visibility before/after adding/removing a team member, including preservation of direct assignment. All changes roll back.

## Admin category management lab (migration 0025)

Run `tests/rls/admin_categories.sql` as `helpdesk_app` after migration 0025. The rollback-only lab checks forged roles, direct privilege denial, duplicates, stale versions, no-op audit, destination activation, old/new ticket routing, rejected inactive/stale submissions, and the team deactivation guard. All lab records roll back.

## Ticket archive lab (migration 0028)

Run `tests/rls/ticket_archive.sql` as the restricted `helpdesk_app` role in the seeded `helpdesk_lite` database after applying migration 0028. The lab rolls back its synthetic ticket and audit events. It checks active admin authorization, closed-ticket eligibility, optimistic versions, archive visibility, owner-only RLS boundaries, and preservation of the restored record.
