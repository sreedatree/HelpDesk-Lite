from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request


@dataclass(frozen=True)
class Account:
    id: UUID
    role: Literal["requester", "agent", "admin"]


def require_account(request: Request) -> Account:
    # Authentication middleware will set this after verifying the sign-in
    # and loading an active account. HTTP inputs cannot set request state.
    account = getattr(request.state, "account", None)
    if not isinstance(account, Account):
        raise HTTPException(401, "Sign-in required.", headers={"WWW-Authenticate": "Bearer"})
    return account
