"""Admin-only category directory, routing changes and audit."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.admin_accounts import Page
from app.admin_teams import Name, Version
from app.identity import Account, require_account
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/admin/categories", tags=["Admin categories"])


def require_admin(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can manage categories.")
    return account


Admin = Annotated[Account, Depends(require_admin)]


class Category(BaseModel):
    id: UUID
    name: str
    team_id: UUID
    team_name: str
    team_active: bool
    is_active: bool
    version: int


class RoutingTeam(BaseModel):
    id: UUID
    name: str


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    team_id: UUID


class CategoryChange(CategoryCreate):
    version: Version
    is_active: StrictBool


class CategoryAudit(BaseModel):
    id: UUID
    actor_id: UUID
    actor_name: str
    action: Literal["created", "updated"]
    details: dict
    occurred_at: datetime


class CategoryPage(BaseModel):
    items: list[Category]
    has_next: bool


class AuditPage(BaseModel):
    items: list[CategoryAudit]
    has_next: bool


def query(request, response, account, sql, params, *, write=False):
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Category management is unavailable.")
    try:
        with engine.begin() as connection:
            if not write:
                connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text(sql), params).mappings()
            return Category.model_validate(rows.one()) if write else rows.all()
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None)
        errors = {
            "P0231": (403, "An active admin account is required."),
            "P0251": (404, "Category unavailable."),
            "P0252": (409, "This category changed. Refresh before saving again."),
            "P0253": (422, "Choose an active routing team."),
            "23505": (409, "A category with that name already exists."),
            "22023": (422, "Invalid category change or filter."),
            "40001": (409, "Concurrent change. Refresh and try again."),
            "40P01": (409, "Concurrent change. Refresh and try again."),
            "42883": (503, "Category management is unavailable. Apply migration 0025."),
        }
        if code in errors:
            raise HTTPException(*errors[code]) from error
        if isinstance(error, OperationalError):
            raise HTTPException(503, "Category management is unavailable.") from error
        raise
    except TimeoutError as error:
        raise HTTPException(503, "Category management is unavailable.") from error


@router.get("", response_model=CategoryPage)
def list_categories(request: Request, response: Response, account: Admin, page: Page = 1,
                    q: Annotated[str, Query(max_length=120)] = ""):
    rows = query(request, response, account, "SELECT * FROM public.list_admin_categories(:page,:q)",
                 {"page": page, "q": q.strip().replace("\x00", "")})
    return CategoryPage(items=[Category.model_validate(row) for row in rows[:25]], has_next=len(rows)>25)


@router.get("/routing-teams", response_model=list[RoutingTeam])
def list_routing_teams(request: Request, response: Response, account: Admin):
    rows = query(request, response, account, "SELECT * FROM public.list_category_routing_teams()", {})
    return [RoutingTeam.model_validate(row) for row in rows]


@router.post("", response_model=Category, status_code=201)
def create_category(change: CategoryCreate, request: Request, response: Response, account: Admin):
    return query(request, response, account, "SELECT * FROM public.admin_save_category(NULL,NULL,:name,:team_id,true)",
                 change.model_dump(), write=True)


@router.patch("/{category_id}", response_model=Category)
def change_category(category_id: UUID, change: CategoryChange, request: Request, response: Response, account: Admin):
    return query(request, response, account, "SELECT * FROM public.admin_save_category(:category,:version,:name,:team_id,:is_active)",
                 {"category": category_id, **change.model_dump()}, write=True)


@router.get("/{category_id}/audit", response_model=AuditPage)
def list_audit(category_id: UUID, request: Request, response: Response, account: Admin, page: Page = 1):
    rows = query(request, response, account, "SELECT * FROM public.list_category_audit(:category,:page)",
                 {"category": category_id, "page": page})
    return AuditPage(items=[CategoryAudit.model_validate(row) for row in rows[:25]], has_next=len(rows)>25)
