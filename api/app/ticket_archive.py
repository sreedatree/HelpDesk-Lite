"""Version-checked admin archive and restore endpoints."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.identity import Account, require_account
from app.tickets import TicketVersion, set_ticket_identity

router = APIRouter(prefix="/api/v1/tickets", tags=["Ticket archive"])


class ArchivedTicket(BaseModel):
    id: UUID
    title: str
    status: Literal["open", "in_progress", "closed"]
    version: int
    archived_at: datetime
    archived_by: str | None


class ArchivedPage(BaseModel):
    items: list[ArchivedTicket]
    has_next: bool


class ArchiveResult(BaseModel):
    id: UUID
    archived: bool


def require_admin(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can manage ticket archives.")
    return account


def archive_error(error: DBAPIError) -> HTTPException:
    errors = {
        "P0231": (403, "Only active admins can manage ticket archives."),
        "P0281": (404, "Ticket unavailable."),
        "P0282": (409, "Ticket changed or is not eligible. Refresh and review its current state."),
        "22023": (422, "Invalid archive request."),
        "42883": (503, "Ticket archives are unavailable. Apply migration 0028."),
    }
    code = getattr(error.orig, "sqlstate", None)
    if code in errors:
        return HTTPException(*errors[code])
    if isinstance(error, OperationalError):
        return HTTPException(503, "Ticket archives are unavailable.")
    raise error


@router.get("/archived", response_model=ArchivedPage)
def list_archived(request: Request, response: Response,
                  account: Annotated[Account, Depends(require_admin)],
                  page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1) -> ArchivedPage:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket archives are unavailable.")
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text("SELECT * FROM public.list_archived_tickets(:page)"),
                                      {"page": page}).mappings().all()
            return ArchivedPage(items=[ArchivedTicket.model_validate(row) for row in rows[:25]], has_next=len(rows) > 25)
    except DBAPIError as error:
        raise archive_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Ticket archives are unavailable.") from error


def change_archive(ticket_id: UUID, change: TicketVersion, request: Request, response: Response,
                   account: Account, archive: bool) -> ArchiveResult:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket archives are unavailable.")
    try:
        with engine.begin() as connection:
            set_ticket_identity(connection, account)
            connection.execute(text("SELECT public.admin_change_ticket_archive(:id, :version, :archive)"),
                               {"id": ticket_id, "version": change.version, "archive": archive}).scalar_one()
        return ArchiveResult(id=ticket_id, archived=archive)
    except DBAPIError as error:
        raise archive_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Ticket archives are unavailable.") from error


@router.post("/{ticket_id}/archive", response_model=ArchiveResult)
def archive_ticket(ticket_id: UUID, change: TicketVersion, request: Request, response: Response,
                   account: Annotated[Account, Depends(require_admin)]) -> ArchiveResult:
    return change_archive(ticket_id, change, request, response, account, True)


@router.post("/{ticket_id}/restore", response_model=ArchiveResult)
def restore_ticket(ticket_id: UUID, change: TicketVersion, request: Request, response: Response,
                   account: Annotated[Account, Depends(require_admin)]) -> ArchiveResult:
    return change_archive(ticket_id, change, request, response, account, False)
