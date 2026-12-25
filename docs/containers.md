# Phase 7.3 | Docker container packaging

**User story:** As a developer, I want to build and start the same application
components in an isolated environment on my machine and in CI, so that I can
rehearse packaging and database initialization reproducibly without touching
existing development databases.

A Docker image packages application files, dependencies and a runtime. A
container is a running instance of that image. Compose describes how several
services start together, and a named volume preserves database files after a
container is stopped or recreated.

## Architecture

| Service | Purpose | Local host access |
| --- | --- | --- |
| postgres | PostgreSQL 18, fictional-data named volume, restricted runtime and separate owner logins | No published port |
| migrate | Runs all Alembic migrations as the owner, verifies current head, then exits successfully | None |
| api | FastAPI runtime image, non-root user, restricted database credentials | http://127.0.0.1:18001/health and /ready |
| web | Next.js built image, non-root user, production-mode placeholder | http://127.0.0.1:13000/ |

The database must be healthy before migration starts. The API waits for the
migration service to complete successfully, and the web service waits for the
API readiness check. Service names act as internal DNS names on the Compose
network. The PostgreSQL 18 volume mounts at /var/lib/postgresql, not the older
/var/lib/postgresql/data path. The build contexts explicitly allow only necessary
source and dependency manifests, excluding local databases, uploads and environment
configuration.

**Security boundary:** This is a packaging and startup smoke test, not a deployed
help desk or a second login environment. The actual ticket UI and demo proxy
are development-only, and the Entra development server requires a separate
loopback database. In the smoke stack the web deliberately shows its existing
sign-in-required placeholder, all protected API calls reject unauthenticated
requests, and the development proxy returns 404. We do not bypass either guard.
The existing host demo and Microsoft sign-in environments remain unchanged.
The file attachment feature is not enabled in this stack.

The fixed passwords in Compose are exclusively for the fictional, disposable
database, not deployment secrets. Never copy real tickets, credentials or
Entra information into this project. Host-facing ports bind to loopback only.
There is no production deployment, cloud connection or image publishing.

## Install and run locally

On this Apple silicon Mac, install [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/)
and start it. Confirm the engine and Compose are available:

```sh
docker version
docker compose version
```

From the HelpDesk-Lite repository root, run:

```sh
docker compose -p helpdesk-lite-smoke -f compose.yaml config --quiet
bash infrastructure/docker/smoke.sh
```

The script builds the two app images and starts the separate containers, verifies
migration head, inserts existing fictional fixtures into the Docker volume,
checks that the runtime role sees zero tickets without an identity, and checks
the HTTP health/readiness and authorization boundaries. The normal local ports
3000 and 8001/8002 are unaffected. View service state and logs:

```sh
docker compose -p helpdesk-lite-smoke -f compose.yaml ps -a
docker compose -p helpdesk-lite-smoke -f compose.yaml logs
```

The migrate container should show Exited (0); the long-running services should
be healthy. Open http://127.0.0.1:13000/ to verify the placeholder, and
http://127.0.0.1:18001/ready to verify database connectivity.

Stop the smoke stack without deleting its volume:

```sh
docker compose -p helpdesk-lite-smoke -f compose.yaml down
```

Only if you intentionally want to erase the **fictional Docker volume** from
this Compose project, use `docker compose -p helpdesk-lite-smoke -f compose.yaml down --volumes`.
Never point these commands at another project or remove your host PostgreSQL
data. The hosted CI job deletes its own disposable volume after every run.

## Acceptance

The sixth Quality checks job, Container packaging smoke test, validates and
executes the same script in GitHub Actions. Student confirmed all six jobs
passed on commit `9445751` (December 25, 2026); hosted logs were not
independently inspected.

Local Mac rehearsal passed on December 25, 2026 (student-provided terminal log,
commit `9445751`). Docker Desktop 4.103.0, Engine 29.10.2 and Compose v5.8.1
ran on Apple silicon. Builds completed, PostgreSQL/API/web became healthy,
migration completed at `h0028_ticket_archive`, fictional fixtures were seeded,
and the script reported migration, RLS, readiness and fail-closed web success.
Phase 7.3 is accepted for the packaging smoke-test scope.

The Dockerfiles use official base image tags and locked app dependencies.
Base OS/image vulnerability scanning, immutable image digests, production
authentication, private object storage, backup/recovery and deployment
hardening are still separate work. Phase 7.4 will introduce Azurite for
isolated Azure storage development, not live blob access.
