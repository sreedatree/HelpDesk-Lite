import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import read_ticket_page


TEAM_ID = UUID(int=7)


def request(app, path, **params):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.get(path, params=params)
    return asyncio.run(run())


@pytest.mark.parametrize("role", ["requester", "agent", "admin"])
def test_team_options_require_identity_and_query_all_visible_tickets(role):
    app = create_app()
    engine = MagicMock()
    app.state.database = engine
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value = [
        {"id": TEAM_ID, "name": "Hardware"},
    ]

    path = "/api/v1/tickets/filter-options"
    assert request(app, path).status_code == 401
    connection.execute.assert_not_called()

    account = Account(UUID(int=1), role)
    app.dependency_overrides[require_account] = lambda: account
    response = request(app, path, q="nonexistent", page=5)
    assert response.status_code == 200
    assert response.json() == {"teams": [{"id": str(TEAM_ID), "name": "Hardware"}]}
    readonly, identity, team_query = connection.execute.call_args_list
    assert "READ ONLY" in str(readonly.args[0])
    assert identity.args[1] == {"user_id": str(account.id), "role": role}
    sql = str(team_query.args[0])
    assert "SELECT DISTINCT team.id, team.name" in sql
    assert "FROM public.tickets AS ticket" in sql
    assert "JOIN public.teams AS team ON team.id = ticket.team_id" in sql
    assert "ticket.deleted_at IS NULL" in sql
    assert "team.is_active" not in sql
    assert "LIMIT" not in sql


def test_team_options_empty_queue_returns_empty_options():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value = []
    response = request(app, "/api/v1/tickets/filter-options")
    assert response.status_code == 200
    assert response.json() == {"teams": []}


def test_team_filter_is_bound_and_shared_between_count_and_page():
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 0
    connection.execute.return_value.mappings.return_value = []
    response = read_ticket_page(
        engine, Account(UUID(int=1), "agent"), "open", 1, 25,
        q="printer", priority="awaiting_triage", team_id=TEAM_ID,
    )
    assert response.total == 0
    for query in connection.execute.call_args_list[-2:]:
        sql, params = query.args
        assert "team_id = :team_id" in str(sql)
        assert "priority IS NULL" in str(sql)
        assert "status = :status" in str(sql)
        assert params["team_id"] == TEAM_ID
        assert params["search_text"] == "printer"


@pytest.mark.parametrize("path", ["/api/v1/tickets", "/api/v1/tickets/export.xlsx"])
def test_invalid_team_id_is_rejected(path):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()
    assert request(app, path, team_id="hardware").status_code == 422
    app.state.database.connect.assert_not_called()
