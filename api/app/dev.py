"""Loopback-only API launcher for fictional accounts."""

from argparse import ArgumentParser
from getpass import getpass
from os import environ, getenv
from pathlib import Path
from sys import stdin
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import OperationalError, TimeoutError
import uvicorn

from app.attachment_storage import LocalAttachmentStorage
from app.database import build_engine, check_database
from app.identity import Account, require_account
from app.main import create_app

FIXTURES = {
    "Maya": UUID("10000000-0000-4000-8000-000000000001"),
    "Leo": UUID("10000000-0000-4000-8000-000000000002"),
    "Jo": UUID("10000000-0000-4000-8000-000000000003"),
    "Ari": UUID("10000000-0000-4000-8000-000000000004"),
    "Kim": UUID("10000000-0000-4000-8000-000000000005"),
}


def load_local_account(engine: Engine, account_id: UUID) -> Account:
    with engine.begin() as connection:
        connection.execute(
            text("SELECT set_config('app.user_id', :account_id, true)"),
            {"account_id": str(account_id)},
        )
        row = connection.execute(
            text("SELECT role, is_active FROM public.users WHERE id = :account_id"),
            {"account_id": account_id},
        ).one_or_none()
    # Tokens identify fixed fictional accounts; access follows current database role.
    if account_id not in FIXTURES.values() or row is None or not row.is_active or row.role not in ("requester", "agent", "admin"):
        raise HTTPException(403, "Local account is unavailable.")
    return Account(account_id, row.role)


def create_local_app(tokens: dict[str, str]) -> FastAPI:
    if getenv("HELPDESK_AUTH_MODE", "disabled") != "disabled" or getenv("APP_ENV", "local") != "local":
        raise RuntimeError("Fictional accounts are local-only and cannot be used with Entra")
    application = create_app()
    application.state.attachment_storage = LocalAttachmentStorage(Path(__file__).resolve().parents[1] / "uploads")
    bearer = HTTPBearer(auto_error=False, description="Paste the generated local token for Maya, Leo, Jo, Kim, or Ari.")

    def local_account(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Account:
        if request.client is None or request.client.host != "127.0.0.1":
            raise HTTPException(403, "Local connections only.")
        if credentials is not None:
            supplied = credentials.credentials.encode()
            for name, token in tokens.items():
                if compare_digest(supplied, token.encode()):
                    engine = request.app.state.database
                    if engine is None:
                        raise HTTPException(503, "Ticket storage is unavailable.")
                    try:
                        return load_local_account(engine, FIXTURES[name])
                    except (OperationalError, TimeoutError) as error:
                        raise HTTPException(503, "Ticket storage is unavailable.") from error
        raise HTTPException(401, "Local sign-in required.", headers={"WWW-Authenticate": "Bearer"})

    application.dependency_overrides[require_account] = local_account
    application.openapi_schema = None
    original_openapi = application.openapi

    def local_openapi() -> dict:
        schema = original_openapi()
        components = schema.setdefault("components", {})
        components.setdefault("securitySchemes", {})["LocalBearer"] = {
            "type": "http",
            "scheme": "bearer",
            "description": "Use a token printed in the local launcher terminal.",
        }
        for path, methods in schema["paths"].items():
            if path in {"/api/v1/tickets", "/api/v1/categories", "/api/v1/me", "/api/v1/me/preferences"} or path.startswith(("/api/v1/tickets/", "/api/v1/deadline-reminders", "/api/v1/deadline-escalations", "/api/v1/admin/accounts", "/api/v1/admin/teams", "/api/v1/admin/categories")):
                for operation in methods.values():
                    operation["security"] = [{"LocalBearer": []}]
        return schema

    application.openapi = local_openapi
    return application


def main() -> None:
    parser = ArgumentParser(description="Start the local Swagger rehearsal server.")
    parser.add_argument("--prompt-password", action="store_true", help="Read the database password from the terminal.")
    args = parser.parse_args()
    if getenv("DEV_AUTH") != "1":
        raise SystemExit("Set DEV_AUTH=1 to enable the local account simulation.")
    database_url = make_url(getenv("DATABASE_URL", "") or "postgresql+psycopg://")
    if (
        database_url.drivername != "postgresql+psycopg"
        or database_url.host not in {"127.0.0.1", "localhost"}
        or database_url.database != "helpdesk_lite"
        or database_url.username != "helpdesk_app"
        or database_url.query
        or (args.prompt_password and database_url.password is not None)
    ):
        raise SystemExit("Use the dedicated local helpdesk_lite database and helpdesk_app login.")
    if args.prompt_password:
        if not stdin.isatty():
            raise SystemExit("Run --prompt-password in an interactive terminal.")
        password = getpass("Password for helpdesk_app: ")
        if not password:
            raise SystemExit("Enter the helpdesk_app database password.")
        environ["PGPASSWORD"] = password
        engine = build_engine(database_url.render_as_string(hide_password=False))
        try:
            check_database(engine)
        except (OperationalError, TimeoutError):
            raise SystemExit("Could not connect to helpdesk_lite as helpdesk_app. Check the password and database.") from None
        finally:
            engine.dispose()
        print("PostgreSQL connection verified.", flush=True)

    tokens = {name: token_urlsafe(32) for name in FIXTURES}
    for name, token in tokens.items():
        print(f"{name} Swagger token: {token}", flush=True)
    uvicorn.run(create_local_app(tokens), host="127.0.0.1", port=8001, proxy_headers=False)


if __name__ == "__main__":
    main()
