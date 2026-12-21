# HelpDesk Lite web

The frontend equivalent of Python requirements.txt is [package.json](package.json), with exact resolved dependency versions in [pnpm-lock.yaml](pnpm-lock.yaml). Use Node and pnpm 11.5.2. From this directory, run:

```sh
pnpm install --frozen-lockfile
pnpm dev
```

If pnpm is not installed, replace pnpm in those commands with npx --yes pnpm@11.5.2.

Start the FastAPI development launcher on port 8001 using the [API setup](../api/README.md). Open http://127.0.0.1:3000 in Chrome or Safari and paste one of the local tokens into My Tickets. Use Switch account to clear that token and view the other account. Tokens are kept in memory until you switch accounts or reload.

The default ticket table uses standard HTML. With a valid local Kendo license, run pnpm dev:kendo to view the Meridian grid. The Kendo commands run license activation before starting or building. Keep license files and keys outside Git.

The local ticket proxy is available only in development. The production build does not expose local token sign-in. Microsoft sign-in comes later.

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
