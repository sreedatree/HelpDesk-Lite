import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import OVERDUE_CONDITION

PATH = "/api/v1/tickets/operational-counts"
ADMIN_ID = UUID(int=1)


def call(app):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(PATH)
    return asyncio.run(request())


def mock_app(role="admin"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(ADMIN_ID, role)
    app.state.database = MagicMock()
    return app


def test_authentication_required():
    assert call(create_app()).status_code == 401


@pytest.mark.parametrize("role", ["requester", "agent"])
def test_admin_only(role):
    app = mock_app(role)
    assert call(app).status_code == 403
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("row", [
    dict(total=8, open=3, in_progress=2, closed=3, overdue=2, low=1, normal=2, high=3, awaiting_triage=2),
    dict(total=0, open=0, in_progress=0, closed=0, overdue=0, low=0, normal=0, high=0, awaiting_triage=0),
])
def test_snapshot_counts_and_shared_predicate(row):
    app = mock_app()
    connection = app.state.database.begin.return_value.__enter__.return_value
    as_of = datetime(2026, 12, 24, tzinfo=timezone.utc)
    connection.execute.return_value.mappings.return_value.one.return_value = {
        **row, "as_of": as_of, "private_ticket_title": "not returned",
    }
    result = call(app)
    assert result.status_code == 200
    assert result.headers["Cache-Control"] == "no-store"
    assert result.json() == {**row, "as_of": "2026-12-24T00:00:00Z"}
    assert connection.execute.call_count == 3
    assert "SET TRANSACTION READ ONLY" in str(connection.execute.call_args_list[0].args[0])
    assert "app.user_id" in str(connection.execute.call_args_list[1].args[0])
    assert connection.execute.call_args_list[1].args[1] == {"user_id": str(ADMIN_ID), "role": "admin"}
    sql = str(connection.execute.call_args_list[2].args[0])
    assert OVERDUE_CONDITION in sql
    assert "WHERE deleted_at IS NULL" in sql
    assert "count(*) FILTER (WHERE priority IS NULL)" in sql
    assert "LIMIT" not in sql and "OFFSET" not in sql


def test_unavailable_database():
    app = mock_app()
    app.state.database = None
    assert call(app).status_code == 503


def test_operational_error_is_safe():
    app = mock_app()
    app.state.database.begin.side_effect = OperationalError("private sql", {}, Exception("private details"))
    result = call(app)
    assert result.status_code == 503
    assert result.json()["detail"] == "Ticket counts are unavailable."
