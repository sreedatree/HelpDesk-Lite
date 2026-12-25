# Phase 7.2 | Code quality and dependency security

**Goal:** As a developer, I want repeatable static code checks and dependency
security scans before merging changes, so that regressions and known vulnerable
packages are visible early.

| Tool | Scope | CI behavior |
| --- | --- | --- |
| Ruff 0.17.8 | Python app, tests, migrations and scripts | Fails on selected lint violations (E4, E7, E9 and F). |
| ESLint 10.17.0 + Next.js config 16.4.5 | Next.js, React and TypeScript source and tests | Fails on errors outside the tracked baseline. Warnings remain visible. |
| pip-audit 2.10.1 | Exact versions in the Python app/dev and quality-tool locks | Fails on known advisories or scan failure. |
| pnpm 11.5.2 audit | Frontend lockfile including development packages | Fails on known advisories or scan failure. |

The Python tooling has its own version-pinned requirements file. It is installed
separately from the API runtime so scanner dependencies cannot replace the API's
tested versions. The frontend lint dependencies are development-only and locked
through pnpm; the existing direct runtime dependency versions remain unchanged.
Next.js's optional Babel peer is now recorded in the lock because the lint stack
brings Babel in. No license, database or Microsoft account is required.

## Run locally

From the repository root, create a separate tooling environment:

```sh
cd api
python3 -m venv .venv-quality
.venv-quality/bin/python -m pip install -r requirements-quality.lock
.venv-quality/bin/python -m ruff check app tests migrations scripts
.venv-quality/bin/python -m pip_audit -r requirements-dev.lock --no-deps --disable-pip --strict
.venv-quality/bin/python -m pip_audit -r requirements-quality.lock --no-deps --disable-pip --strict
cd ../web
pnpm install --frozen-lockfile
pnpm lint
pnpm audit
```

If the pnpm command is unavailable on your Mac, install the declared version or
use a temporary npm prefix, as was done during implementation. Do not regenerate
the pnpm lock with npm. Stop the local frontend before changing its installed
dependencies, or run the checks on a clean checkout.

## Baseline and follow-up

Initial Ruff checks passed without code changes. ESLint reported five existing
`react-hooks/set-state-in-effect` errors (two in admin accounts and one each in
ticket attachments, ticket comments and the ticket client) plus two
`react-hooks/exhaustive-deps` warnings in the ticket client. The five errors are
tracked in `web/eslint-suppressions.json` by file and rule count; this is not a
global rule disable. More violations than the tracked count in a file, or errors
in new files/rules, fail the lint run. Warnings are visible, not yet gating.

Before release, resolve these React findings with regression tests of account
switching, loading and permission-dependent controls, then run
`pnpm exec eslint . --prune-suppressions` and review the diff. Do not add new
suppressions just to make CI green. A count-based baseline cannot distinguish
a new violation replacing an old one in the same file, so code review still
matters. ESLint 10 is supported by the installed Next config, but three plugins
(import, JSX accessibility and React) have peer ranges that stop at ESLint 9.
The actual lint invocation worked; revisit compatibility when updating Next.js.

All three local dependency audit invocations reported no known vulnerabilities
on December 25, 2026. An audit checks published advisories for known package
versions at that moment; it is not a guarantee of security or a replacement for
authorization tests, code review or secret scanning. The Python locks are pinned
but not hash-verified; adding hashes and reviewing supply-chain controls remain
future hardening work.

## Hosted acceptance

Accepted December 25, 2026: the student confirmed all five jobs passed on
commit `ed15728`; the hosted logs were not independently inspected. The React
lint baseline and warnings remain open follow-up work.

Push the changes to the existing stacked CI feature branch. Verify all five
Quality checks jobs succeed. If a scanner reports a vulnerability, review the
advisory, dependency path, affected versions and exposure; update the relevant
dependency in a focused change, regenerate its lock and rerun tests. Do not use
automatic force-fix, ignore lists or continue-on-error to manufacture a pass.
If a scanner service is unavailable, distinguish infrastructure failure from a
finding and retry once the service recovers.

A successful run does not deploy the application or complete live Entra acceptance.
