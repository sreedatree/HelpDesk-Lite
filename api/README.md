# HelpDesk Lite API

From this directory, use Python 3.14 to set up the development environment and run the smoke test.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pytest -q
```

Start the server on your Mac.

```sh
.venv/bin/python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/health for the JSON response or http://127.0.0.1:8000/docs for the interactive API documentation.

The health route checks that the HTTP process responds. It has no database or sign-in dependency. Ticket routes will follow the [ticket API contract](../docs/ticket-api.md).

## PostgreSQL readiness

Set DATABASE_URL in the server process environment to a SQLAlchemy PostgreSQL URL using the postgresql+psycopg driver. For local development, use a dedicated HelpDesk Lite database and its application login. Keep credentials outside Git.

With the API running, GET /ready returns 200 and {"status":"ready"} when PostgreSQL answers SELECT 1. An unset URL or failed connection returns 503 and {"status":"unavailable"}. GET /health still returns 200 while the API responds. Readiness checks connectivity. Schema migrations and ticket access are verified separately.

## Create and migrate the local database

From the API directory, use the following examples with your local PostgreSQL admin account. Replace postgres if your admin has a different name. On this Mac, the tools are in /Library/PostgreSQL/18/bin if they are missing from PATH. The createuser commands prompt for passwords for the new roles.

```sh
createuser -h 127.0.0.1 -U postgres -P helpdesk_owner
createuser -h 127.0.0.1 -U postgres -P helpdesk_app
createdb -h 127.0.0.1 -U postgres -O helpdesk_owner helpdesk_lite
```

Use libpq's password file or provide PGPASSWORD privately for the command you are running. Use the owner password for the migration and the separate application password for FastAPI. Keep both out of shell history and Git.

```sh
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m alembic upgrade head

# Optional fictional accounts and Networking category for local development.
psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_lite -f seeds/local.sql

DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_lite \
  .venv/bin/python -m uvicorn app.main:app --port 8001
```

Open http://127.0.0.1:8001/docs and execute GET /ready. Port 8001 lets you use the new configuration if an earlier API is still running on 8000. The application role needs connectivity for this check. The ticket read migration grants the application role SELECT on tickets and team memberships, subject to row-level security. The API still needs to supply authenticated identity in each transaction before it can read tickets. Full-text search also comes in a later migration.

To review the migration without connecting to a database, run .venv/bin/python -m alembic upgrade head --sql.

## Verify ticket read protection

After applying the migrations, connect as helpdesk_app and run the following SQL in the dedicated local database.

```sql
SELECT row_security_active('public.tickets');
SELECT count(*) FROM public.tickets;
```

Expect true and zero without a request identity. To check role-specific visibility with populated fixtures, run the [disposable RLS lab](../docs/rls.md). The migration assumes the roles and public schema in the setup above. It adds no write permissions. Only a trusted backend should hold the application database credentials, since the policies rely on transaction settings assigned by that backend.
