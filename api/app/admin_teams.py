"""Admin-only teams, memberships and versioned audit."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from app.admin_accounts import Page
from app.identity import Account, Role, require_account
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/admin/teams", tags=["Admin teams"])
def require_admin(account: Annotated[Account, Depends(require_account)]) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Only admins can manage teams.")
    return account


Admin = Annotated[Account, Depends(require_admin)]
Version = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
Name = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Team(BaseModel):
    id: UUID
    name: str
    is_active: bool
    version: int


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class TeamChange(TeamCreate):
    version: Version
    is_active: StrictBool


class MembershipChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Version
    is_member: StrictBool


class Member(BaseModel):
    id: UUID
    name: str
    role: Role
    is_active: bool


class TeamAudit(BaseModel):
    id: UUID
    actor_id: UUID
    actor_name: str
    action: Literal["created", "updated", "member_added", "member_removed"]
    details: dict
    occurred_at: datetime


class TeamPage(BaseModel):
    items: list[Team]
    has_next: bool


class MemberPage(BaseModel):
    items: list[Member]
    has_next: bool


class AuditPage(BaseModel):
    items: list[TeamAudit]
    has_next: bool


def query(request, response, account, sql, params, *, write=False):
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Team management is unavailable.")
    try:
        with engine.begin() as connection:
            if not write:
                connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            rows = connection.execute(text(sql), params).mappings()
            return Team.model_validate(rows.one()) if write else rows.all()
    except DBAPIError as error:
        code = getattr(error.orig, "sqlstate", None)
        errors = {
            "P0231": (403, "An active admin account is required."),
            "P0241": (404, "Team unavailable."),
            "P0242": (409, "This team changed. Refresh before saving again."),
            "P0243": (409, "Active categories still route to this team. Change routing first."),
            "P0244": (422, "Choose an existing active agent and active team when adding members."),
            "23505": (409, "A team with that name already exists."),
            "22023": (422, "Invalid team change or filter."),
            "40001": (409, "Concurrent change. Refresh and try again."),
            "40P01": (409, "Concurrent change. Refresh and try again."),
            "42883": (503, "Team management is unavailable. Apply migration 0024."),
        }
        if code in errors:
            raise HTTPException(*errors[code]) from error
        if isinstance(error, OperationalError):
            raise HTTPException(503, "Team management is unavailable.") from error
        raise
    except TimeoutError as error:
        raise HTTPException(503, "Team management is unavailable.") from error


@router.get("", response_model=TeamPage)
def list_teams(request: Request, response: Response, account: Admin, page: Page = 1,
               q: Annotated[str, Query(max_length=120)] = ""):
    rows = query(request, response, account, "SELECT * FROM public.list_admin_teams(:page,:q)",
                 {"page": page, "q": q.strip().replace("\x00", "")})
    return TeamPage(items=[Team.model_validate(row) for row in rows[:25]], has_next=len(rows)>25)


@router.post("", response_model=Team, status_code=201)
def create_team(change: TeamCreate, request: Request, response: Response, account: Admin):
    return query(request, response, account, "SELECT * FROM public.admin_save_team(NULL,NULL,:name,true)",
                 change.model_dump(), write=True)


@router.patch("/{team_id}", response_model=Team)
def change_team(team_id: UUID, change: TeamChange, request: Request, response: Response, account: Admin):
    return query(request, response, account, "SELECT * FROM public.admin_save_team(:team,:version,:name,:is_active)",
                 {"team": team_id, **change.model_dump()}, write=True)


@router.get("/{team_id}/members", response_model=MemberPage)
def list_members(team_id: UUID, request: Request, response: Response, account: Admin, page: Page = 1):
    rows = query(request, response, account, "SELECT * FROM public.list_admin_team_members(:team,:page)",
                 {"team": team_id, "page": page})
    return MemberPage(items=[Member.model_validate(row) for row in rows[:25]], has_next=len(rows)>25)


@router.patch("/{team_id}/members/{user_id}", response_model=Team)
def change_membership(team_id: UUID, user_id: UUID, change: MembershipChange,
                      request: Request, response: Response, account: Admin):
    return query(request, response, account, "SELECT * FROM public.admin_change_team_member(:team,:version,:user,:is_member)",
                 {"team": team_id, "user": user_id, **change.model_dump()}, write=True)


@router.get("/{team_id}/audit", response_model=AuditPage)
def list_audit(team_id: UUID, request: Request, response: Response, account: Admin, page: Page = 1):
    rows = query(request, response, account, "SELECT * FROM public.list_team_audit(:team,:page)",
                 {"team": team_id, "page": page})
    return AuditPage(items=[TeamAudit.model_validate(row) for row in rows[:25]], has_next=len(rows)>25)
