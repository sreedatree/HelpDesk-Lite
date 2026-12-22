from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.identity import Account, require_account
from app.ticket_comments import CommentSubmission
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/tickets", tags=["Internal notes"])
PAGE_SIZE = 25


class InternalNote(BaseModel):
    id: UUID
    author_name: str
    author_role: Literal["agent", "admin"]
    body: str
    created_at: datetime


class InternalNotePage(BaseModel):
    items: list[InternalNote]
    has_next: bool


def require_staff(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role not in ("agent", "admin"):
        raise HTTPException(403, "Staff access required.")
    return account


def note_error(error: DBAPIError) -> HTTPException:
    code = getattr(error.orig, "sqlstate", None)
    if code == "P0191":
        return HTTPException(404, "Ticket unavailable.")
    if code == "P0192":
        return HTTPException(409, "This note request was already used for different text.")
    if code == "P0193":
        return HTTPException(403, "Staff access required.")
    if code == "P0194":
        return HTTPException(409, "Closed tickets are read-only. Reopen the ticket before adding notes.")
    if code == "22023":
        return HTTPException(422, "Enter a valid note of 1 to 5000 characters.")
    if code in ("42P01", "42883"):
        return HTTPException(503, "Internal notes are unavailable. Apply migration 0020.")
    if isinstance(error, OperationalError):
        return HTTPException(503, "Internal notes are unavailable.")
    raise error


@router.get("/{ticket_id}/internal-notes", response_model=InternalNotePage)
def list_internal_notes(
    ticket_id: UUID,
    request: Request,
    response: Response,
    account: Annotated[Account, Depends(require_staff)],
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
) -> InternalNotePage:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Internal notes are unavailable.")
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                set_ticket_identity(connection, account)
                parent = connection.execute(text("SELECT id FROM public.tickets WHERE id = :ticket_id"),
                                            {"ticket_id": ticket_id}).scalar_one_or_none()
                if parent is None:
                    raise HTTPException(404, "Ticket unavailable.")
                rows = connection.execute(text("""
                    SELECT id, author_name, author_role, body, created_at
                    FROM public.ticket_internal_notes WHERE ticket_id = :ticket_id
                    ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset
                """), {"ticket_id": ticket_id, "limit": PAGE_SIZE + 1, "offset": (page - 1) * PAGE_SIZE}).mappings().all()
                return InternalNotePage(items=[InternalNote.model_validate(row) for row in rows[:PAGE_SIZE]],
                                   has_next=len(rows) > PAGE_SIZE)
    except DBAPIError as error:
        raise note_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Internal notes are unavailable.") from error


@router.post("/{ticket_id}/internal-notes", response_model=InternalNote, status_code=201,
             responses={200: {"model": InternalNote, "description": "Safe retry of the same note"}})
def add_internal_note(
    ticket_id: UUID,
    submission: CommentSubmission,
    request: Request,
    response: Response,
    account: Annotated[Account, Depends(require_staff)],
) -> InternalNote:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Internal notes are unavailable.")
    try:
        with engine.begin() as connection:
            set_ticket_identity(connection, account)
            row = connection.execute(text("""
                SELECT id, author_name, author_role, body, created_at, created
                FROM public.add_internal_ticket_note(:ticket_id, :request_id, :body)
            """), {"ticket_id": ticket_id, **submission.model_dump()}).mappings().one()
            note = InternalNote.model_validate(row)
            response.status_code = 201 if row["created"] else 200
            return note
    except DBAPIError as error:
        raise note_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Internal notes are unavailable.") from error
