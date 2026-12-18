from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.tickets import OVERDUE_CONDITION, set_ticket_identity


router = APIRouter(prefix="/api/v1/deadline-escalations", tags=["Deadline escalations"])


class DeadlineEscalation(BaseModel):
    ticket_id: UUID
    title: str
    cycle_no: int
    due_at: datetime
    escalated_at: datetime


@router.get("", response_model=list[DeadlineEscalation])
def list_deadline_escalations(
    request: Request, account: Annotated[Account, Depends(require_account)],
) -> list[DeadlineEscalation]:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can see deadline escalations.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Escalation storage is unavailable.")

    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text(f"""
                SELECT tickets.id AS ticket_id, tickets.title, tickets.cycle_no, tickets.due_at,
                       escalation.created_at AS escalated_at
                FROM public.tickets
                JOIN public.deadline_escalations AS escalation
                  ON escalation.ticket_id = tickets.id AND escalation.cycle_no = tickets.cycle_no
                WHERE {OVERDUE_CONDITION}
                ORDER BY tickets.due_at, tickets.id
                LIMIT 25
            """)).mappings()
            return [DeadlineEscalation.model_validate(row) for row in rows]
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) == "42P01":
            raise HTTPException(503, "Escalation tables are missing. Apply migration 0014.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Escalation storage is unavailable.") from error
