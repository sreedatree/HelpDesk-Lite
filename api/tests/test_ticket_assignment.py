import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from sqlalchemy.exc import ProgrammingError

from app import ticket_assignment
from app.identity import Account, require_account
from app.main import create_app

ADMIN = UUID(int=1)
TICKET = UUID(int=2)
AGENT = UUID(int=3)
OPTIONS = "/api/v1/tickets/assignment-agents"
ASSIGN = f"/api/v1/tickets/{TICKET}/assign"
PAYLOAD = {"version": 1, "assignee_id": str(AGENT)}


def call(app, path=OPTIONS, method="GET", **kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(request())


def mocked(role="admin"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(ADMIN, role)
    app.state.database = MagicMock()
    return app


def test_auth_required():
    app = create_app()
    assert call(app).status_code == 401
    assert call(app, ASSIGN, "POST", json=PAYLOAD).status_code == 401


@pytest.mark.parametrize("role", ["requester", "agent"])
def test_role_denials_before_storage(role):
    app = mocked(role)
    assert call(app).status_code == 403
    assert call(app, ASSIGN, "POST", json=PAYLOAD).status_code == 403
    app.state.database.begin.assert_not_called()


def test_listing_active_agents_uses_narrow_function_and_safe_projection():
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.all.return_value = [
        {"id": AGENT, "name": "Kim", "verified_email": "not-in-response"},
    ]
    response = call(app)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [{"id": str(AGENT), "name": "Kim"}]
    assert "public.list_assignment_agents()" in str(connection.execute.call_args.args[0])
    assert connection.execute.call_args_list[1].args[1] == {"user_id": str(ADMIN), "role": "admin"}


def test_assignment_calls_atomic_writer_and_reads_detail(monkeypatch):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = TICKET
    detail = MagicMock()
    monkeypatch.setattr(ticket_assignment, "read_ticket_detail", detail)
    from fastapi import Request, Response
    request = Request({"type": "http", "app": app})
    response = Response()
    result = ticket_assignment.assign_ticket(
        TICKET, ticket_assignment.AssignmentChange(**PAYLOAD), request, response, Account(ADMIN, "admin"))
    assert result is detail.return_value
    assert response.headers["cache-control"] == "no-store"
    sql, params = connection.execute.call_args.args
    assert "public.admin_assign_ticket(" in str(sql)
    assert params == {"ticket_id": TICKET, "version": 1, "assignee_id": AGENT}
    detail.assert_called_once_with(connection, TICKET)


@pytest.mark.parametrize("payload", [
    {"assignee_id": str(AGENT)}, {"version": 1}, {"version": 0, "assignee_id": str(AGENT)},
    {"version": "1", "assignee_id": str(AGENT)}, {"version": 1, "assignee_id": None},
    {"version": 1, "assignee_id": "bad"}, {**PAYLOAD, "team_id": str(AGENT)},
    {**PAYLOAD, "status": "closed"}, {**PAYLOAD, "actor_id": str(AGENT)},
])
def test_bad_payload(payload):
    app = mocked()
    assert call(app, ASSIGN, "POST", json=payload).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("code,status", [
    ("P0221", 404), ("P0222", 422), ("P0223", 403), ("P0224", 409),
    ("22023", 422), ("42883", 503),
])
def test_writer_errors(code, status):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.side_effect = [MagicMock(), ProgrammingError("stmt", {}, SimpleNamespace(sqlstate=code))]
    assert call(app, ASSIGN, "POST", json=PAYLOAD).status_code == status


def test_missing_migration_directory():
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.side_effect = [MagicMock(), MagicMock(), ProgrammingError("stmt", {}, SimpleNamespace(sqlstate="42883"))]
    response = call(app)
    assert response.status_code == 503
    assert "0022" in response.json()["detail"]


def mocked_without_database():
    app = mocked()
    app.state.database = None
    return app


def test_database_unavailable():
    app = mocked_without_database()
    assert call(app).status_code == 503
    assert call(app, ASSIGN, "POST", json=PAYLOAD).status_code == 503
