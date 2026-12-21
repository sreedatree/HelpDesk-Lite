import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.engine import Engine

from app.identity import Account, require_account
from app.main import create_app


TICKET_ID = UUID(int=2)
AUDIT_PATH = f"/api/v1/tickets/{TICKET_ID}/audit"


def get_audit(app: FastAPI, params: dict[str, int] | None = None) -> httpx.Response:
    async def request() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.get(AUDIT_PATH, params=params)

    return asyncio.run(request())


@pytest.mark.parametrize("role", ["requester", "agent"])
def test_audit_rejects_non_admin_before_querying(role):
    app = create_app()
    app.state.database = MagicMock(spec=Engine)
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), role)

    response = get_audit(app)

    assert response.status_code == 403
    app.state.database.begin.assert_not_called()


def test_admin_gets_a_bounded_page_of_audit_events():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "admin")
    app.state.database = MagicMock(spec=Engine)
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.return_value = TICKET_ID
    connection.execute.return_value.mappings.return_value.all.return_value = [
        {
            "id": UUID(int=index),
            "action": "ticket_priority_changed",
            "actor_name": "Ari",
            "occurred_at": datetime(2026, 12, 20, tzinfo=timezone.utc),
            "changed_fields": {"priority": {"from": "low", "to": "normal"}},
        }
        for index in range(26)
    ]

    response = get_audit(app, params={"page": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["has_next"] is True
    assert len(body["items"]) == 25
    assert body["items"][0]["actor_name"] == "Ari"
    assert body["items"][0]["changed_fields"] == {"priority": {"from": "low", "to": "normal"}}
    assert connection.execute.call_args.args[1] == {"ticket_id": TICKET_ID, "limit": 26, "offset": 25}


def test_admin_gets_404_for_an_unavailable_ticket():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "admin")
    app.state.database = MagicMock(spec=Engine)
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.return_value = None

    response = get_audit(app)

    assert response.status_code == 404
    assert "audit_log" not in str(connection.execute.call_args.args[0])
