"""Current admin queue totals, using the same ticket scope and overdue rule."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.tickets import OVERDUE_CONDITION, set_ticket_identity

router = APIRouter(prefix="/api/v1/tickets", tags=["Operational counts"])


class OperationalCounts(BaseModel):
    as_of: datetime
    total: int = Field(ge=0)
    open: int = Field(ge=0)
    in_progress: int = Field(ge=0)
    closed: int = Field(ge=0)
    overdue: int = Field(ge=0)
    low: int = Field(ge=0)
    normal: int = Field(ge=0)
    high: int = Field(ge=0)
    awaiting_triage: int = Field(ge=0)


@router.get("/operational-counts", response_model=OperationalCounts)
def get_operational_counts(
    request: Request, response: Response,
    account: Annotated[Account, Depends(require_account)],
) -> OperationalCounts:
    response.headers["Cache-Control"] = "no-store"
    if account.role != "admin":
        raise HTTPException(403, "Only admins can see operational counts.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket counts are unavailable.")

    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            # One aggregate statement: every count uses the same snapshot and
            # transaction time, never the currently loaded page of tickets.
            result = connection.execute(text(f"""
                SELECT transaction_timestamp() AS as_of,
                    count(*) AS total,
                    count(*) FILTER (WHERE status = 'open') AS open,
                    count(*) FILTER (WHERE status = 'in_progress') AS in_progress,
                    count(*) FILTER (WHERE status = 'closed') AS closed,
                    count(*) FILTER (WHERE {OVERDUE_CONDITION}) AS overdue,
                    count(*) FILTER (WHERE priority = 'low') AS low,
                    count(*) FILTER (WHERE priority = 'normal') AS normal,
                    count(*) FILTER (WHERE priority = 'high') AS high,
                    count(*) FILTER (WHERE priority IS NULL) AS awaiting_triage
                FROM public.tickets
                WHERE deleted_at IS NULL
            """)).mappings().one()
            return OperationalCounts.model_validate(result)
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) in {"42P01", "42703"}:
            raise HTTPException(503, "Ticket counts are unavailable. Check database migrations.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket counts are unavailable.") from error
