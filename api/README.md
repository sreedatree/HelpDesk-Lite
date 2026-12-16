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
