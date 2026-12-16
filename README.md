# HelpDesk Lite
A 12-week solo project for a campus IT desk. **Current stage: requirements and design draft.** Start with [the backlog](docs/backlog.md), then review [the design](docs/design.md). No services are running yet.

## The demo
Maya reports a broken lab printer. A Hardware agent claims the ticket, adds a private diagnosis and closes the ticket with a public resolution. Maya sees the resolution. A second student searching for the exact printer name gets zero results, including in Excel. An administrator verifies the history.

## Scope
Build one responsive web app for one school. Use three roles, one ticket workflow and synthetic data. Success means completing the demo, passing isolation tests on a real PostgreSQL instance, and reproducing the build from a clean checkout. Defer multiple organizations, live chat, AI routing, custom workflows and mobile. Keep the API independent of the web UI for a future mobile client.

## Task board
Move one row at a time from Ready to Doing, Review and Done. Each week ends with a demo and a reviewed pull request.

| Week | State | Work | Evidence |
|---|---|---|---|
| 1 | Review | Adapt the 13 stories in your own words | Explain what each role cannot do |
| 2 | Ready | Draw the ERD, review five screens and API, record three decisions | Walk through the demo and failure cases |
| 3 | Planned | web/ and api/, Compose, PostgreSQL, Azurite, migrations, seed, pre-commit, CI | Clean startup and green health check |
| 4 | Planned | Microsoft sign-in, user mapping, roles, RLS | Isolation tests pass before ticket UI work |
| 5 | Planned | Create, read, update, archive and restore tickets | Three roles complete their part of the workflow |
| 6 | Planned | Kendo Grid, paging, sorting, filters | Refresh preserves filtered URL |
| 7 | Planned | Global ticket search and Excel | Compare all matching IDs across two users |
| 8 | Planned | Comments, private notes and files | Reject invalid uploads and hidden notes |
| 9 | Planned | Admin, audit, dashboard, concurrency, notifications | Two-tab conflict and accurate counts |
| 10 | Planned | Regression, accessibility, dependency and security reviews | Publish test results and address failures |
| 11 | Planned | Staging, monitoring, backup and rollback | Recover a test deployment and restore a backup |
| 12 | Planned | Release, demo, retrospective and maintenance | Reproduce locally, fix one reported bug with a regression test |

## First study session
Pick story 2. Write a sample request, decide what happens if the category is inactive, and sketch the confirmation screen. Then explain why a second student cannot read that ticket even by guessing its ID. Record the decision before writing implementation code.

## Working with Git

Keep stable releases on `main`. Start each feature or fix from `develop`.
For example, run `git switch develop` then `git switch -c feature/ticket-form`.
Check `git status`, stage specific files, and review `git diff --cached` before committing.
Open a pull request into `develop` with the story number and test results.
After the release checks pass, open a pull request from `develop` into `main`.

The web client belongs in web/, Python service in api/, cross-service tests in tests/,
local infrastructure in infrastructure/ and CI definitions in .github/workflows/.
