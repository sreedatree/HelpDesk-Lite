from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel


Role = Literal["requester", "agent", "admin"]
router = APIRouter(prefix="/api/v1/me", tags=["Account"])


@dataclass(frozen=True)
class Account:
    id: UUID
    role: Role


def require_account(request: Request) -> Account:
    # Authentication middleware will set this after verifying the sign-in
    # and loading an active account. HTTP inputs cannot set request state.
    account = getattr(request.state, "account", None)
    if not isinstance(account, Account):
        raise HTTPException(401, "Sign-in required.", headers={"WWW-Authenticate": "Bearer"})
    return account


class AccountProfile(BaseModel):
    id: UUID
    role: Role


@router.get("", response_model=AccountProfile)
def get_current_account(account: Annotated[Account, Depends(require_account)]) -> AccountProfile:
    return AccountProfile(id=account.id, role=account.role)
