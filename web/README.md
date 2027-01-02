# HelpDesk Lite web

The frontend equivalent of Python requirements.txt is [package.json](package.json), with exact resolved dependency versions in [pnpm-lock.yaml](pnpm-lock.yaml). Use Node and pnpm 11.5.2. From this directory, run:

```sh
pnpm install --frozen-lockfile
pnpm dev
```

If pnpm is not installed, use npx --yes pnpm@11.5.2 install --frozen-lockfile to install dependencies. Once installed, npm run dev starts the same dev script without needing pnpm on PATH.

Start the FastAPI development launcher on port 8001 using the [API setup](../api/README.md). Open http://127.0.0.1:3000 in Chrome or Safari and paste one of the local tokens into My Tickets. Use Switch account to clear that token and view the other account. Tokens are kept in memory until you switch accounts or reload. If a saved queue URL contains search or filter parameters, sign in again after reloading to restore those choices.

The default ticket table uses standard HTML. With a valid local Kendo license, run pnpm dev:kendo to view the Meridian grid. The Kendo commands run license activation before starting or building. Keep license files and keys outside Git.

The local ticket proxy is available only in development. The production build does not expose local token sign-in. Microsoft sign-in is implemented in opt-in Entra development mode; production sign-in is not enabled.

## Submit a ticket

Apply the latest Alembic migration as the database owner and restart the local FastAPI launcher. Run the local seeds if the Networking category is missing. Sign in on the web page with the new Maya token, choose **New Ticket**, and submit a short sample report. The form loads current categories from FastAPI and refreshes the list after saving. Switch to Leo and confirm the new report is absent from his list.

If Turbopack cannot start the file watcher, use `WATCHPACK_POLLING=true pnpm exec next dev --webpack --hostname 127.0.0.1` from this directory.

## Reopen a ticket from the web app

With the API running on migration 0009 or later, sign in as the requester and
open an eligible Closed ticket. If **Lab network adapter** was already reopened
in Swagger, sign in as Jo to start and resolve it again, then switch to Leo.
Select **Reopen ticket** and check that the details show Open and preserve the
earlier notes under **Resolution history**. A closed ticket shows the reopening
deadline in your local time. The server enforces the deadline.


## Saved queue links

Search text, status, priority, team, category, requester, assignee, overdue,
updated date range, sort and page are synchronized with the browser address bar.
For example, `/?sort=priority_desc&q=printer&status=open&page=2`.
The URL contains only queue parameters, not a login token, and default sort
and page are omitted. Search text and filter IDs are visible in links and browser
history, so do not put confidential search text in a link you share. The recipient
must sign in independently and sees only tickets permitted by database RLS.

Refreshing the browser or opening a copied link restores the applied state after
sign-in. Clear search and Clear filters remove their respective query parameters;
the sort remains intact. Switch account resets the whole queue URL. Invalid URL
values are ignored and a stale page is brought back within the available range.
Typing replaces the current history entry instead of adding one per search.

Run the dependency-free URL tests with Node 26:

```sh
node --test tests/ticket-query.test.mjs
```

## Admin assignment

With migration 0022 and the Kim fixture applied, sign in as Ari. The admin queue shows an Assignment column with an Assign/Reassign shortcut to ticket details. Select an active agent and save; the grid and audit history refresh. A cross-team assignment grants direct ticket access without moving the routed team or resetting the SLA. Requesters and agents cannot assign tickets, and closed tickets have no assignment action. See the [API acceptance instructions](../api/README.md#test-admin-assignment-migration-0022).

## Admin account management

After migration 0023, sign in as Ari and open **Manage accounts**. Search by name, choose Manage, set role and account status, review the change, and confirm. Each saved change appends account audit history. A conflict refreshes the directory and requires reviewing the new version. Back to ticket queue returns to the existing queue. Self-demotion or deactivation signs out the current admin if another active admin exists; the last active admin cannot be removed. See [acceptance steps](../api/README.md#test-admin-account-management-migration-0023).

### Team management

After migration 0024, Ari can open **Manage teams** from the admin queue. Search or create teams, edit name/status, review and confirm changes, add/remove support agents and view the team audit. Existing ticket assignments are preserved. Deactivation is blocked when active categories route there. See [acceptance steps](../api/README.md#test-admin-team-management-migration-0024).

### Category management

After migration 0025, Ari can use **Manage categories** to search, create, rename, reroute, deactivate and reactivate categories and see audit history. Selecting a new active team changes only future submissions; existing tickets keep their routing and assignments. Inactive categories are hidden from the new-ticket form. See the API README acceptance steps.

## Microsoft Entra development sign-in

Use the isolated API on port 8002 and the separate PostgreSQL database described in [Entra development setup](../docs/entra-development.md). The configuration file at the repository root is ignored by Git and contains only the development identifiers. Stop the existing frontend before switching modes.

```sh
source ../.env.entra.local
npm run dev
```

Open exactly `http://localhost:3000`. Microsoft sign-in uses the /auth/redirect bridge, not the demo token form. A local app sign-out clears the application session; it does not globally sign the user out of Microsoft. The student verified sign-in, ticket creation and sign-out/sign-in. Broader authorization and renewal checks remain pending. To return to demo mode, stop the frontend, unset HELPDESK_AUTH_MODE, ENTRA_TENANT_ID, ENTRA_API_CLIENT_ID and ENTRA_SPA_CLIENT_ID, then run npm run dev with the demo backend on 8001.
