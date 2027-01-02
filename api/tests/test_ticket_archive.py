import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from sqlalchemy.exc import ProgrammingError

from app.identity import Account, require_account
from app.main import create_app

ADMIN = UUID(int=1)
TICKET = UUID(int=2)
LIST = "/api/v1/tickets/archived"
ARCHIVE = f"/api/v1/tickets/{TICKET}/archive"
RESTORE = f"/api/v1/tickets/{TICKET}/restore"


def call(app, path, method="GET", **kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(request())


def mocked(role="admin"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(ADMIN, role)
    app.state.database = MagicMock()
    return app


@pytest.mark.parametrize("path,method", [(LIST, "GET"), (ARCHIVE, "POST"), (RESTORE, "POST")])
def test_archive_auth(path, method):
    assert call(create_app(), path, method, json={"version": 1}).status_code == 401
    for role in ("requester", "agent"):
        app = mocked(role)
        assert call(app, path, method, json={"version": 1}).status_code == 403
        app.state.database.begin.assert_not_called()


def test_paginated_safe_projection():
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    row = {"id": TICKET, "title": "Closed ticket", "status": "closed", "version": 2,
           "archived_at": datetime.now(timezone.utc), "archived_by": "Ari", "description": "not returned"}
    connection.execute.return_value.mappings.return_value.all.return_value = [row] * 26
    result = call(app, LIST + "?page=2")
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json()["has_next"] is True
    assert len(result.json()["items"]) == 25
    assert "description" not in result.json()["items"][0]
    assert connection.execute.call_args.args[1] == {"page": 2}


@pytest.mark.parametrize("path,archived", [(ARCHIVE, True), (RESTORE, False)])
def test_versioned_archive_and_restore(path, archived):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    result = call(app, path, "POST", json={"version": 7})
    assert result.status_code == 200
    assert result.json() == {"id": str(TICKET), "archived": archived}
    assert result.headers["cache-control"] == "no-store"
    sql, params = connection.execute.call_args.args
    assert "admin_change_ticket_archive" in str(sql)
    assert params == {"id": TICKET, "version": 7, "archive": archived}


@pytest.mark.parametrize("body", [{}, {"version": 0}, {"version": "1"}, {"version": 1, "actor_id": str(ADMIN)}])
def test_invalid_change(body):
    app = mocked()
    assert call(app, ARCHIVE, "POST", json=body).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("code,status", [("P0231", 403), ("P0281", 404), ("P0282", 409), ("42883", 503)])
def test_database_errors(code, status):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.side_effect = ProgrammingError("query", {}, SimpleNamespace(sqlstate=code))
    assert call(app, ARCHIVE, "POST", json={"version": 1}).status_code == status
