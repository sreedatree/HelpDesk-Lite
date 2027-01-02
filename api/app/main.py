from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from os import getenv
from time import perf_counter
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import make_url

from app.admin_accounts import router as accounts_router
from app.admin_teams import router as teams_router
from app.admin_categories import router as admin_categories_router
from app.categories import router as categories_router
from app.database import build_engine, check_database
from app.deadline_escalations import router as escalations_router
from app.deadline_reminders import router as reminders_router
from app.identity import router as identity_router
from app.entra import EntraConfig, EntraVerifier
from app.ticket_assignment import router as assignment_router
from app.ticket_archive import router as archive_router
from app.ticket_counts import router as counts_router
from app.ticket_attachments import router as attachments_router
from app.ticket_audit import router as audit_router
from app.ticket_comments import router as comments_router
from app.ticket_internal_notes import router as internal_notes_router
from app.tickets import router as tickets_router
from app.workspace_preferences import router as preferences_router

request_logger = logging.getLogger("uvicorn.error")


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ready", "unavailable"]


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    config = EntraConfig.from_environment()
    application.state.entra_auth = EntraVerifier(config) if config else None
    database_url = getenv("DATABASE_URL")
    deployment = getenv("HELPDESK_DEPLOYMENT", "local")
    if deployment not in ("local", "staging"):
        raise RuntimeError("Unknown HELPDESK_DEPLOYMENT")
    if deployment == "staging" and (config is None or getenv("DEV_AUTH") == "1"):
        raise RuntimeError("Staging requires Microsoft authentication and forbids demo authentication")
    if config:
        if not database_url:
            raise RuntimeError("Entra authentication requires DATABASE_URL")
        url = make_url(database_url)
        if deployment == "local":
            if (url.drivername != "postgresql+psycopg" or url.host not in ("127.0.0.1", "localhost")
                    or url.database != "helpdesk_entra_dev" or url.username != "helpdesk_app" or url.query):
                raise RuntimeError("Entra development requires the isolated local helpdesk_entra_dev database and restricted helpdesk_app role")
        elif (url.drivername != "postgresql+psycopg" or not url.host
              or url.host in ("127.0.0.1", "localhost", "api", "postgres")
              or url.database != "helpdesk_staging" or url.username != "helpdesk_app"
              or not url.password or dict(url.query) != {"sslmode": "verify-full"}):
            raise RuntimeError("Staging requires a remote TLS-verified helpdesk_staging database and restricted helpdesk_app role")
    engine = build_engine(database_url) if database_url else None
    application.state.deployment = deployment
    application.state.database = engine
    try:
        yield
    finally:
        if engine is not None:
            engine.dispose()


service_router = APIRouter(tags=["Service"])


@service_router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@service_router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
def readiness(request: Request, response: Response) -> ReadinessResponse:
    engine = request.app.state.database
    if engine is not None:
        try:
            check_database(engine)
            return ReadinessResponse(status="ready")
        except SQLAlchemyError:
            pass

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="unavailable")


def create_app() -> FastAPI:
    application = FastAPI(title="HelpDesk Lite API", lifespan=lifespan)

    @application.middleware("http")
    async def staging_request_log(request: Request, call_next):
        if getattr(request.app.state, "deployment", "local") != "staging":
            return await call_next(request)
        correlation_id = str(uuid4())
        start = perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = correlation_id
            return response
        finally:
            route = request.scope.get("route")
            template = route.path if route is not None else "unmatched"
            request_logger.info("request_id=%s method=%s route=%s status=%s duration_ms=%d",
                                correlation_id, request.method, template, status_code,
                                round((perf_counter() - start) * 1000))

    application.include_router(service_router)
    application.include_router(assignment_router)
    application.include_router(archive_router)
    application.include_router(counts_router)
    application.include_router(tickets_router)
    application.include_router(audit_router)
    application.include_router(comments_router)
    application.include_router(internal_notes_router)
    application.include_router(attachments_router)
    application.include_router(categories_router)
    application.include_router(identity_router)
    application.include_router(preferences_router)
    application.include_router(accounts_router)
    application.include_router(teams_router)
    application.include_router(admin_categories_router)
    application.include_router(reminders_router)
    application.include_router(escalations_router)
    return application


app = create_app()
