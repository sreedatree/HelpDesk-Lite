# Phase 7.1 | Continuous integration

The [Quality checks workflow](../.github/workflows/quality.yml) runs on feature,
develop and main pushes, pull requests (including stacked feature branches), and
manual dispatch once the workflow is on the default branch. Jobs run independently
on temporary Ubuntu runners. New changes to the same ref cancel obsolete runs.

| Job | What it proves |
| --- | --- |
| API tests | The locked Python dependencies install and the pytest suite passes. |
| Frontend checks | The frozen pnpm dependency graph installs, Node tests pass, TypeScript and ESLint checks pass, and Next.js compiles. |
| Python lint and dependency audit | Ruff checks application and test code; pip-audit checks the locked application, developer-tool and local storage SDK dependencies. |
| Frontend dependency audit | pnpm audits the locked frontend graph, including development dependencies. |
| Fresh migrations and RLS | All Alembic revisions apply to two empty PostgreSQL 18 databases and the SQL permission/rollback labs pass with fictional data. |
| Container packaging smoke test | Builds the API and web images, initializes PostgreSQL, migrates, verifies RLS and checks the fail-closed HTTP endpoints (Phase 7.3; hosted acceptance reported). |
| Azurite private storage smoke test | Builds the isolated Azure SDK probe, verifies private object access, integrity, create-scoped SAS and cleanup (Phase 7.4; hosted acceptance reported). |
| Chromium browser regressions | Starts a separate migrated and seeded PostgreSQL test database, real FastAPI demo server and Next.js development server; runs 38 Playwright scenarios with fictional accounts in the expanded suite (four Phase 7.5 scenarios accepted locally and on CI; all 38 scenarios passed locally in Chromium; expanded hosted acceptance pending). |

The database job starts a fresh PostgreSQL service container, creates a schema owner
and a separate non-superuser runtime role, applies migrations as the owner, and
executes application permission labs as the restricted role. The separate
bootstrap lab uses a fictional tenant UUID and the owner-only bootstrap function.
The conceptual RLS lab runs with setup privileges, but tests its restrictions as
a limited role. The runner and service data are discarded afterward.

No local or production databases, actual Microsoft credentials, Kendo license,
cloud storage, or deployment credentials are used. The test-only database passwords
in the workflow are not real secrets. Checkout does not retain a GitHub write token.
A green build checks compilation only: it does not enable or deploy the
development-only frontend auth or proxy.

## Local checks

From the repository root:

```sh
(cd api && .venv/bin/python -m pytest -q)
(cd api && .venv/bin/python -m alembic upgrade head --sql)
(cd web && node --test tests/*.test.mjs)
(cd web && npm run typecheck -- --incremental false)
```

The offline SQL command generates migration statements without connecting to
PostgreSQL. It is not a substitute for the hosted fresh-database job. The local
npm command simply uses the installed dependencies; CI uses the declared
pnpm 11.5.2 and frozen lockfile.

## First hosted acceptance

Accepted December 25, 2026: the student confirmed all three jobs were green on
commit `88d629d` (workflow run #2). The initial run failed and the service-context
configuration was corrected. The hosted logs were not independently inspected.

1. Commit the workflow and accompanying documentation on a dedicated feature
   branch based on the accepted operational-counts checkpoint.
2. Push the feature branch. On GitHub, open **Actions** and select **Quality checks**
   for that branch and commit.
3. Confirm all jobs are green (three in Phase 7.1; five in Phase 7.2; six in Phase 7.3; seven in Phase 7.4; eight in Phase 7.5). Open any failed job and review the failing
   step, then fix and push again. If the workflow cannot be pushed, verify the
   authenticated GitHub credential has permission to modify Actions workflows.
4. Record the actual run result in the learning log. Keep the branch stacked;
   do not merge to main or develop while the outstanding live Entra role and
   session acceptance checks remain unresolved.

Phase 7.2 adds linting and dependency auditing; see [quality and security](quality-security.md). Phase 7.3 adds the isolated [Compose smoke stack](containers.md). Phase 7.4 adds [Azurite](azurite.md).
Phase 7.5 adds [Chromium/Playwright regression tests](browser-testing.md). Phase 7.6 expands the same browser job with [accessibility and responsive checks](accessibility.md); the job count remains eight. Release automation is a later step. A successful CI run is not a production release.
