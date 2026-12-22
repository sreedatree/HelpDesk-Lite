"""Admin-only assignment options and version-checked writes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.identity import Account, require_account
from app.tickets import TicketDetail, TicketVersion, read_ticket_detail, set_ticket_identity

router = APIRouter(prefix="/api/v1/tickets", tags=["Admin assignment"])


class AssignmentAgent(BaseModel):
    id: UUID
    name: str


class AssignmentChange(TicketVersion):
    assignee_id: UUID


def require_admin(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can assign tickets.")
    return account


def assignment_error(error: DBAPIError) -> HTTPException:
    code = getattr(error.orig, "sqlstate", None)
    errors = {
        "P0221": (404, "Ticket unavailable."),
        "P0222": (422, "Choose an active support agent."),
        "P0223": (403, "Only admins can assign tickets."),
        "P0224": (409, "Ticket changed or is closed. Review its current details."),
        "22023": (422, "Invalid assignment."),
        "42883": (503, "Ticket assignment is unavailable. Apply migration 0022."),
    }
    if code in errors:
        return HTTPException(*errors[code])
    if isinstance(error, OperationalError):
        return HTTPException(503, "Ticket assignment is unavailable.")
    raise error


@router.get("/assignment-agents", response_model=list[AssignmentAgent])
def list_assignment_agents(request: Request, response: Response,
                           account: Annotated[Account, Depends(require_admin)]) -> list[AssignmentAgent]:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket assignment is unavailable.")
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text("SELECT id, name FROM public.list_assignment_agents()")).mappings().all()
            return [AssignmentAgent.model_validate(row) for row in rows]
    except DBAPIError as error:
        raise assignment_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Ticket assignment is unavailable.") from error


@router.post("/{ticket_id}/assign", response_model=TicketDetail)
def assign_ticket(ticket_id: UUID, change: AssignmentChange, request: Request, response: Response,
                  account: Annotated[Account, Depends(require_admin)]) -> TicketDetail:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket assignment is unavailable.")
    try:
        with engine.begin() as connection:
            set_ticket_identity(connection, account)
            connection.execute(text("""
                SELECT public.admin_assign_ticket(:ticket_id, :version, :assignee_id)
            """), {"ticket_id": ticket_id, **change.model_dump()}).scalar_one()
            return read_ticket_detail(connection, ticket_id)
    except DBAPIError as error:
        raise assignment_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Ticket assignment is unavailable.") from error
