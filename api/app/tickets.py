from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError, TimeoutError

from app.identity import Account, require_account

TicketStatus = Literal["open", "in_progress", "closed"]
router = APIRouter(prefix="/api/v1/tickets", tags=["Tickets"])


class TicketSummary(BaseModel):
    id: UUID
    title: str
    impact: Literal["minor", "workaround", "blocked"]
    status: TicketStatus
    priority: Literal["low", "normal", "high"] | None
    category_id: UUID
    team_id: UUID
    requester_id: UUID
    assignee_id: UUID | None
    created_at: datetime
    updated_at: datetime
    version: int


class TicketPage(BaseModel):
    items: list[TicketSummary]
    total: int
    page: int
    page_size: int


def read_ticket_page(
    engine: Engine,
    account: Account,
    status: TicketStatus | None,
    page: int,
    page_size: int,
) -> TicketPage:
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(
                text("""
                    SELECT set_config('app.user_id', :user_id, true),
                           set_config('app.role', :role, true)
                """),
                {"user_id": str(account.id), "role": account.role},
            )
            # Both queries run as the application role under the same RLS
            # policies and transaction snapshot.
            predicate = "WHERE status = :status" if status is not None else ""
            filters = {"status": status} if status is not None else {}
            total = connection.execute(
                text(f"SELECT count(*) FROM public.tickets {predicate}"),
                filters,
            ).scalar_one()
            rows = connection.execute(
                text(f"""
                    SELECT id, title, impact, status, priority, category_id,
                           team_id, requester_id, assignee_id, created_at, updated_at, version
                    FROM public.tickets {predicate}
                    ORDER BY updated_at DESC, id DESC
                    LIMIT :page_size OFFSET :offset
                """),
                {**filters, "page_size": page_size, "offset": (page - 1) * page_size},
            ).mappings()
            items = [TicketSummary.model_validate(row) for row in rows]

    return TicketPage(items=items, total=total, page=page, page_size=page_size)


@router.get("", response_model=TicketPage)
def list_tickets(
    request: Request,
    account: Annotated[Account, Depends(require_account)],
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    status: TicketStatus | None = None,
) -> TicketPage:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return read_ticket_page(engine, account, status, page, page_size)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error
