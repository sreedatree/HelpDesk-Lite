from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, TimeoutError

from app.identity import Account, require_account


router = APIRouter(prefix="/api/v1/categories", tags=["Categories"])


class CategoryOption(BaseModel):
    id: UUID
    name: str


@router.get("", response_model=list[CategoryOption])
def list_categories(
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> list[CategoryOption]:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("""
                SELECT category.id, category.name
                FROM public.categories AS category
                JOIN public.teams AS team ON team.id = category.team_id
                WHERE category.is_active AND team.is_active
                ORDER BY category.name, category.id
            """)).mappings()
            return [CategoryOption.model_validate(row) for row in rows]
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error
