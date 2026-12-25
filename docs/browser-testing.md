# Phase 7.5 | Automated browser regression testing

Playwright drives a real Chromium browser the same way a user interacts with the
site. Unlike a unit test of a query helper, an end-to-end test checks the actual
UI, Next.js proxy, FastAPI endpoints and PostgreSQL row-level security together.
These first four tests use the existing fictional demo accounts only.

| Scenario | Expected behavior |
| --- | --- |
| Maya and Leo | Each sees only their own tickets; typing search updates the grid, keyboard clearing restores it, team filters are scoped and account switching removes prior filters. |
| Maya | Public replies are visible, staff notes and admin controls are not, unsigned requests return 401, admin and internal-note requests return 403 and another requester's ticket returns 404. |
| Jo | Hardware team tickets and directly assigned cross-team work are visible; unrelated tickets are hidden; internal notes appear. |
| Ari | All four tickets are visible, awaiting-triage count filters the queue, and the account directory loads. |

## Run locally

Prerequisites: Docker Desktop running, Node 26.15.0, pnpm 11.5.2, and the
API virtual environment with `requirements-dev.lock` installed.

Stop your existing demo API and Next.js development server with Ctrl+C in
their own Terminal windows before running. The browser-test API uses port
8001 and Next.js also needs exclusive access to its development build directory.
Do not stop PostgreSQL or delete your real development databases.

From the repository root:

```sh
(cd web && pnpm install --frozen-lockfile && pnpm exec playwright install chromium)
bash infrastructure/e2e/run.sh
```

If pnpm is not on your PATH, install it with
`npm install --global pnpm@11.5.2` first. If the API environment is missing,
create it using your Python 3.14 interpreter and install the lock:
`python3.14 -m venv api/.venv`, then
`api/.venv/bin/python -m pip install -r api/requirements-dev.lock`.

Expected result: four passing Chromium tests and removal of the test project.
The script refuses occupied ports or existing test containers/volumes rather
than adopting them. If a previous interrupted run leaves a test volume,
inspect the named project before choosing to remove it. Never run a broad
Docker volume prune for these tests.

## Isolation

- Dedicated Compose project `helpdesk-lite-e2e`, with an empty PostgreSQL
  18 volume and the database bound to loopback port 15434.
- Every migration applies as the fictional schema owner; the API uses a
  restricted runtime role, not a superuser. It seeds only fictional records.
- The existing local demo launcher is used at port 8001; the frontend runs
  at port 13001 in development mode only with Entra and Kendo disabled.
- Generated local tokens live in a private temporary log and are discarded
  when the API exits. Screenshots, traces and video are disabled; do not
  supply or upload real credentials. The tests are read-only with respect
  to tickets and accounts.
- On normal completion or caught failure, the script stops its own API and
  removes only the disposable Compose project and its volume. CI also
  cleans up the dedicated project. No existing application auth, schema,
  local attachments, Entra tenant or hosted deployment is changed.

## Hosted acceptance

The eighth job in the Quality checks workflow installs Chromium and runs the
same script on an ephemeral Ubuntu runner. Check all eight jobs after pushing.
A green browser job does not prove live Entra, Kendo, all ticket mutation
flows, Firefox/WebKit, mobile layout, accessibility or production readiness.

## Verification

December 25, 2026: four tests discovered, TypeScript and production compilation passed, ESLint passed
with the two existing hook warnings, ten frontend unit tests passed, pnpm
audit found no known vulnerabilities, and Compose/YAML/Bash configuration
checks passed. Chromium installed in an isolated test workspace. Docker socket
access and native PostgreSQL shared memory are blocked in the agent sandbox;
the agent could not execute the complete stack independently. The student ran the
full script successfully on the Apple silicon Mac: all four Chromium tests
passed in 14.4 seconds, the PostgreSQL migration head was 0028_ticket_archive,
fictional fixtures were inserted, and the container, volume and network were
removed. Hosted CI acceptance remains pending.
