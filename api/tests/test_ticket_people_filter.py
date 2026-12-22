import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import read_ticket_page

REQUESTER = UUID(int=5)
ASSIGNEE = UUID(int=6)


@pytest.mark.parametrize("assignee, condition, expected", [
    (ASSIGNEE, "assignee_id = :assignee_id", {"assignee_id": ASSIGNEE}),
    ("unassigned", "assignee_id IS NULL", {}),
    (None, "", {}),
])
def test_people_filters_bind_uuids_and_share_count_and_page(assignee, condition, expected):
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 0
    connection.execute.return_value.mappings.return_value = []
    result = read_ticket_page(
        engine, Account(UUID(int=1), "agent"), "open", 2, 25,
        priority="high", q="printer", requester_id=REQUESTER, assignee_id=assignee,
    )
    assert result.total == 0
    for query in connection.execute.call_args_list[-2:]:
        sql, params = query.args
        assert "requester_id = :requester_id" in str(sql)
        if condition:
            assert condition in str(sql)
        else:
            assert "assignee_id IS NULL" not in str(sql)
            assert "assignee_id = :assignee_id" not in str(sql)
        assert params["requester_id"] == REQUESTER
        assert params["search_text"] == "printer"
        assert params["priority"] == "high"
        assert {k: v for k, v in params.items() if k == "assignee_id"} == expected


@pytest.mark.parametrize("path", ["/api/v1/tickets", "/api/v1/tickets/export.xlsx"])
@pytest.mark.parametrize("params", [{"requester_id": "Maya"}, {"requester_id": "unassigned"}, {"assignee_id": "Jo"}])
def test_invalid_people_filters_return_422(path, params):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(path, params=params)

    assert asyncio.run(request()).status_code == 422
    app.state.database.connect.assert_not_called()
