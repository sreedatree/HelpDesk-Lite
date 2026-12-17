# HelpDesk Lite web

Use Node and pnpm 11.5.2. From this directory, run:

```sh
pnpm install --frozen-lockfile
pnpm dev
```

If pnpm is not installed, replace pnpm in those commands with npx --yes pnpm@11.5.2.

Start the FastAPI development launcher on port 8001 using the [API setup](../api/README.md). Open http://127.0.0.1:3000 in Chrome or Safari and paste one of the local tokens into My Tickets. Use Switch account to clear that token and view the other account. Tokens are kept in memory until you switch accounts or reload.

The default ticket table uses standard HTML. With a valid local Kendo license, run pnpm dev:kendo to view the Meridian grid. The Kendo commands run license activation before starting or building. Keep license files and keys outside Git.

The local ticket proxy is available only in development. The production build does not expose local token sign-in. The New Ticket form and Microsoft sign-in come later.
