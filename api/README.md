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
