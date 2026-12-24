"""Admin-only account directory, versioned access changes and audit history."""
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.identity import Account, Role, require_account
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/admin/accounts", tags=["Admin accounts"])
Page = Annotated[int, Query(ge=1, le=2147483647)]


class ManagedAccount(BaseModel):
    id: UUID
    name: str
    role: Role
    is_active: bool
    version: int


class AccountChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Annotated[int, Field(strict=True, ge=1, le=2147483647)]
    role: Role
    is_active: StrictBool


class AccountPage(BaseModel):
    items: list[ManagedAccount]
    has_next: bool


class AccountAudit(BaseModel):
    id: UUID
    actor_id: UUID | None
    actor_name: str
    target_id: UUID
    target_name: str
    changed_fields: dict[str, dict[str, str | bool]]
    occurred_at: datetime


class AuditPage(BaseModel):
    items: list[AccountAudit]
    has_next: bool


def require_admin(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can manage accounts.")
    return account


def account_query(request: Request, response: Response, account: Account, sql: str, params: dict, *, write: bool = False):
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Account management is unavailable.")
    try:
        with engine.begin() as connection:
            if not write:
                connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text(sql), params).mappings()
            if write:
                return ManagedAccount.model_validate(rows.one())
            return rows.all()
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None)
        statuses = {
            "P0231": (403, "An active admin account is required."),
            "P0232": (404, "Account unavailable."),
            "P0233": (409, "This account changed. Refresh before saving again."),
            "P0234": (409, "The last active administrator cannot be deactivated or demoted."),
            "40001": (409, "Concurrent account change. Refresh and try again."),
            "40P01": (409, "Concurrent account change. Refresh and try again."),
            "22023": (422, "Invalid account change or filter."),
            "42883": (503, "Account management is unavailable. Apply migration 0023."),
        }
        if code in statuses:
            raise HTTPException(*statuses[code]) from error
        if isinstance(error, OperationalError):
            raise HTTPException(503, "Account management is unavailable.") from error
        raise
    except TimeoutError as error:
        raise HTTPException(503, "Account management is unavailable.") from error


@router.get("", response_model=AccountPage)
def list_accounts(request: Request, response: Response, account: Annotated[Account, Depends(require_admin)],
                  page: Page = 1, q: Annotated[str, Query(max_length=120)] = "") -> AccountPage:
    rows = account_query(request, response, account, "SELECT * FROM public.list_admin_accounts(:page, :q)",
                         {"page": page, "q": q.strip().replace("\x00", "")})
    return AccountPage(items=[ManagedAccount.model_validate(row) for row in rows[:25]], has_next=len(rows) > 25)


@router.patch("/{account_id}", response_model=ManagedAccount)
def change_account(account_id: UUID, change: AccountChange, request: Request, response: Response,
                   account: Annotated[Account, Depends(require_admin)]) -> ManagedAccount:
    return account_query(request, response, account,
                         "SELECT * FROM public.admin_change_account(:target, :version, :role, :is_active)",
                         {"target": account_id, **change.model_dump()}, write=True)


@router.get("/{account_id}/audit", response_model=AuditPage)
def list_audit(account_id: UUID, request: Request, response: Response,
               account: Annotated[Account, Depends(require_admin)], page: Page = 1) -> AuditPage:
    rows = account_query(request, response, account, "SELECT * FROM public.list_account_audit(:target, :page)",
                         {"target": account_id, "page": page})
    return AuditPage(items=[AccountAudit.model_validate(row) for row in rows[:25]], has_next=len(rows) > 25)
