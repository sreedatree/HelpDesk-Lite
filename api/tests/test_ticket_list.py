import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import app, create_app
from app.tickets import OVERDUE_CONDITION, read_ticket_page


def test_ticket_list_rejects_unverified_identity() -> None:
    async def request_tickets() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.get(
                "/api/v1/tickets",
                headers={"X-User-Id": "10000000-0000-4000-8000-000000000001", "X-Role": "admin"},
            )

    response = asyncio.run(request_tickets())

    assert response.status_code == 401


def test_ticket_search_shares_the_filter_between_count_and_page():
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 2
    connection.execute.return_value.mappings.return_value = []

    page = read_ticket_page(
        engine, Account(UUID(int=1), "requester"), "open", 2, 1,
        overdue_only=True, q="  50%_Done  ",
    )

    count_query, page_query = connection.execute.call_args_list[-2:]
    for query in (count_query, page_query):
        sql, params = query.args
        assert "status = :status" in str(sql)
        assert OVERDUE_CONDITION in str(sql)
        assert "strpos(lower(title), lower(:search_text))" in str(sql)
        assert "strpos(lower(description), lower(:search_text))" in str(sql)
        assert params["search_text"] == "50%_Done"
    assert page_query.args[1]["offset"] == 1
    assert page.total == 2


def test_ticket_search_uses_exact_id_for_a_complete_uuid():
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 1
    connection.execute.return_value.mappings.return_value = []
    ticket_id = UUID("a1767efd-3341-407b-b96c-2df47a1b6505")

    read_ticket_page(engine, Account(UUID(int=1), "requester"), None, 1, 25, q=str(ticket_id).upper())

    count_query, page_query = connection.execute.call_args_list[-2:]
    for query in (count_query, page_query):
        sql, params = query.args
        assert "WHERE id = :search_id" in str(sql)
        assert params["search_id"] == ticket_id


@pytest.mark.parametrize("priority, condition, bound", [
    ("low", "priority = :priority", {"priority": "low"}),
    ("normal", "priority = :priority", {"priority": "normal"}),
    ("high", "priority = :priority", {"priority": "high"}),
    ("awaiting_triage", "priority IS NULL", {}),
])
def test_priority_filter_combines_with_search_status_and_overdue(priority, condition, bound):
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 0
    connection.execute.return_value.mappings.return_value = []
    read_ticket_page(engine, Account(UUID(int=1), "requester"), "open", 1, 25,
                     overdue_only=True, q="printer", priority=priority)
    for query in connection.execute.call_args_list[-2:]:
        sql, params = query.args
        assert condition in str(sql)
        assert "status = :status" in str(sql)
        assert OVERDUE_CONDITION in str(sql)
        assert params["search_text"] == "printer"
        assert {k: v for k, v in params.items() if k == "priority"} == bound


def test_list_rejects_invalid_priority():
    application = create_app()
    application.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")

    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application), base_url="http://testserver",
        ) as client:
            return await client.get("/api/v1/tickets", params={"priority": "urgent"})

    assert asyncio.run(request()).status_code == 422
