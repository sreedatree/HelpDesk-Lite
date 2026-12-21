from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, JsonValue
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.tickets import set_ticket_identity


router = APIRouter(prefix="/api/v1/tickets", tags=["Ticket audit"])
PAGE_SIZE = 25


class AuditEvent(BaseModel):
    id: UUID
    action: str
    actor_name: str
    occurred_at: datetime
    changed_fields: dict[str, JsonValue]


class AuditPage(BaseModel):
    items: list[AuditEvent]
    has_next: bool


@router.get("/{ticket_id}/audit", response_model=AuditPage)
def list_ticket_audit(
    ticket_id: UUID,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
) -> AuditPage:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can view ticket audit history.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Audit storage is unavailable.")

    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            ticket = connection.execute(
                text("SELECT id FROM public.tickets WHERE id = :ticket_id"),
                {"ticket_id": ticket_id},
            ).scalar_one_or_none()
            if ticket is None:
                raise HTTPException(404, "Ticket unavailable.")

            rows = connection.execute(text("""
                SELECT id, action, actor_name, occurred_at, changed_fields
                FROM public.audit_log
                WHERE ticket_id = :ticket_id
                ORDER BY occurred_at DESC, id DESC
                LIMIT :limit OFFSET :offset
            """), {"ticket_id": ticket_id, "limit": PAGE_SIZE + 1, "offset": (page - 1) * PAGE_SIZE}).mappings().all()
            return AuditPage(
                items=[AuditEvent.model_validate(row) for row in rows[:PAGE_SIZE]],
                has_next=len(rows) > PAGE_SIZE,
            )
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) == "42703":
            raise HTTPException(503, "Apply migration 0016 to view ticket audit history.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Audit storage is unavailable.") from error
