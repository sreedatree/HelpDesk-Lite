import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx

from app.identity import Account
from app.main import app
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
