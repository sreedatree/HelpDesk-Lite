from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool, model_validator
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/me/preferences", tags=["Account"])
Theme = Literal["system", "light", "dark"]
Density = Literal["comfortable", "compact"]


class Preferences(BaseModel):
    theme: Theme = "system"
    density: Density = "comfortable"
    sidebar_collapsed: bool = False


class PreferencePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Theme | None = None
    density: Density | None = None
    sidebar_collapsed: StrictBool | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Supply at least one non-null preference.")
        return self


def storage_error() -> HTTPException:
    return HTTPException(503, "Workspace preferences are unavailable.")


@router.get("", response_model=Preferences)
def read_preferences(request: Request, response: Response,
                     account: Annotated[Account, Depends(require_account)]) -> Preferences:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise storage_error()
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            row = connection.execute(text("""
                SELECT theme, density, sidebar_collapsed FROM public.workspace_preferences
                WHERE user_id = :user_id
            """), {"user_id": account.id}).mappings().one_or_none()
            return Preferences.model_validate(row) if row is not None else Preferences()
    except (OperationalError, ProgrammingError, TimeoutError) as error:
        raise storage_error() from error


@router.patch("", response_model=Preferences)
def update_preferences(change: PreferencePatch, request: Request, response: Response,
                       account: Annotated[Account, Depends(require_account)]) -> Preferences:
    response.headers["Cache-Control"] = "no-store"
    engine = request.app.state.database
    if engine is None:
        raise storage_error()
    try:
        with engine.begin() as connection:
            set_ticket_identity(connection, account)
            row = connection.execute(text("""
                INSERT INTO public.workspace_preferences AS prefs (user_id, theme, density, sidebar_collapsed)
                VALUES (:user_id, COALESCE(:theme, 'system'), COALESCE(:density, 'comfortable'),
                        COALESCE(:sidebar_collapsed, false))
                ON CONFLICT (user_id) DO UPDATE SET
                    theme = COALESCE(:theme, prefs.theme),
                    density = COALESCE(:density, prefs.density),
                    sidebar_collapsed = COALESCE(:sidebar_collapsed, prefs.sidebar_collapsed)
                RETURNING theme, density, sidebar_collapsed
            """), {"user_id": account.id, **change.model_dump()}).mappings().one()
            return Preferences.model_validate(row)
    except (OperationalError, ProgrammingError, TimeoutError) as error:
        raise storage_error() from error
