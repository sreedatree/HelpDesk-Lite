from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.tickets import set_ticket_identity


router = APIRouter(prefix="/api/v1/deadline-reminders", tags=["Deadline reminders"])

ELIGIBLE_DEADLINE = """
    ticket.status IN ('open', 'in_progress') AND ticket.deleted_at IS NULL
    AND statement_timestamp() >= ticket.sla_started_at + (ticket.due_at - ticket.sla_started_at) * 0.75
    AND statement_timestamp() < ticket.due_at
"""


class DeadlineReminder(BaseModel):
    ticket_id: UUID
    title: str
    cycle_no: int
    due_at: datetime
    created_at: datetime


class ReminderCheck(BaseModel):
    created_count: int
    reminders: list[DeadlineReminder]


def read_reminders(connection: Connection, account: Account) -> list[DeadlineReminder]:
    rows = connection.execute(
        text("""
            SELECT reminder.ticket_id, ticket.title, reminder.cycle_no, reminder.due_at, reminder.created_at
            FROM public.deadline_reminders AS reminder
            JOIN public.tickets AS ticket ON ticket.id = reminder.ticket_id
            WHERE reminder.recipient_id = :recipient
            ORDER BY reminder.created_at DESC, reminder.ticket_id, reminder.cycle_no DESC
            LIMIT 25
        """),
        {"recipient": account.id},
    ).mappings()
    return [DeadlineReminder.model_validate(row) for row in rows]


def check_deadline_reminders(engine: Engine, account: Account) -> ReminderCheck:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        created_count = connection.execute(
            text(f"""
                WITH eligible AS (
                    SELECT ticket.id, ticket.cycle_no, ticket.assignee_id, ticket.due_at
                    FROM public.tickets AS ticket
                    WHERE ticket.assignee_id = :recipient AND {ELIGIBLE_DEADLINE}
                    ORDER BY ticket.id
                    FOR NO KEY UPDATE OF ticket SKIP LOCKED
                ), inserted AS (
                    INSERT INTO public.deadline_reminders (ticket_id, cycle_no, recipient_id, due_at)
                    SELECT id, cycle_no, assignee_id, due_at FROM eligible
                    ON CONFLICT (ticket_id, cycle_no) DO NOTHING
                    RETURNING 1
                )
                SELECT count(*) FROM inserted
            """),
            {"recipient": account.id},
        ).scalar_one()
        return ReminderCheck(created_count=created_count, reminders=read_reminders(connection, account))


def reminder_storage(request: Request, account: Account) -> Engine:
    if account.role != "agent":
        raise HTTPException(403, "Deadline reminders are available to support agents.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Reminder storage is unavailable.")
    return engine


@router.get("", response_model=list[DeadlineReminder])
def list_deadline_reminders(
    request: Request, account: Annotated[Account, Depends(require_account)],
) -> list[DeadlineReminder]:
    engine = reminder_storage(request, account)
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            return read_reminders(connection, account)
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) == "42P01":
            raise HTTPException(503, "Reminder tables are missing. Apply migration 0012.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Reminder storage is unavailable.") from error


@router.post("/check", response_model=ReminderCheck)
def run_deadline_check(
    request: Request, account: Annotated[Account, Depends(require_account)],
) -> ReminderCheck:
    engine = reminder_storage(request, account)
    try:
        return check_deadline_reminders(engine, account)
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) == "42P01":
            raise HTTPException(503, "Reminder tables are missing. Apply migration 0012.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Reminder storage is unavailable.") from error
