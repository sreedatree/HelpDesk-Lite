"""Loopback-only API launcher for fictional accounts."""

from os import getenv
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import OperationalError, TimeoutError
import uvicorn

from app.identity import Account, require_account
from app.main import create_app

FIXTURES = {
    "Maya": UUID("10000000-0000-4000-8000-000000000001"),
    "Leo": UUID("10000000-0000-4000-8000-000000000002"),
}


def load_requester(engine: Engine, account_id: UUID) -> Account:
    with engine.begin() as connection:
        connection.execute(
            text("SELECT set_config('app.user_id', :account_id, true)"),
            {"account_id": str(account_id)},
        )
        row = connection.execute(
            text("SELECT role, is_active FROM public.users WHERE id = :account_id"),
            {"account_id": account_id},
        ).one_or_none()
    if row is None or not row.is_active or row.role != "requester":
        raise HTTPException(403, "Local requester account is unavailable.")
    return Account(account_id, "requester")


def create_local_app(tokens: dict[str, str]) -> FastAPI:
    application = create_app()
    bearer = HTTPBearer(auto_error=False, description="Paste the generated local token for Maya or Leo.")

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
                        return load_requester(engine, FIXTURES[name])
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
        schema["paths"]["/api/v1/tickets"]["get"]["security"] = [{"LocalBearer": []}]
        return schema

    application.openapi = local_openapi
    return application


def main() -> None:
    if getenv("DEV_AUTH") != "1":
        raise SystemExit("Set DEV_AUTH=1 to enable the local requester simulation.")
    database_url = make_url(getenv("DATABASE_URL", "") or "postgresql+psycopg://")
    if (
        database_url.drivername != "postgresql+psycopg"
        or database_url.host not in {"127.0.0.1", "localhost"}
        or database_url.database != "helpdesk_lite"
        or database_url.username != "helpdesk_app"
        or database_url.query
    ):
        raise SystemExit("Use the dedicated local helpdesk_lite database and helpdesk_app login.")
    tokens = {name: token_urlsafe(32) for name in FIXTURES}
    for name, token in tokens.items():
        print(f"{name} Swagger token: {token}", flush=True)
    uvicorn.run(create_local_app(tokens), host="127.0.0.1", port=8001, proxy_headers=False)


if __name__ == "__main__":
    main()
