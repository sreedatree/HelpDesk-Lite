import asyncio
import sqlite3
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import TICKET_LIST_ORDERS


ORDERS = [
    ("updated_desc", "updated_at DESC, id DESC", [4, 3, 2, 1]),
    ("updated_asc", "updated_at ASC, id DESC", [2, 1, 3, 4]),
    ("title_asc", "lower(title) ASC, id DESC", [2, 1, 4, 3]),
    ("title_desc", "lower(title) DESC, id DESC", [3, 4, 2, 1]),
    ("priority_desc", "CASE priority WHEN 'low' THEN 1 WHEN 'normal' THEN 2 WHEN 'high' THEN 3 END DESC NULLS LAST, id DESC", [3, 4, 1, 2]),
    ("priority_asc", "CASE priority WHEN 'low' THEN 1 WHEN 'normal' THEN 2 WHEN 'high' THEN 3 END ASC NULLS LAST, id DESC", [1, 4, 3, 2]),
    ("status_asc", "CASE status WHEN 'open' THEN 1 WHEN 'in_progress' THEN 2 WHEN 'closed' THEN 3 END ASC, id DESC", [2, 1, 4, 3]),
    ("status_desc", "CASE status WHEN 'open' THEN 1 WHEN 'in_progress' THEN 2 WHEN 'closed' THEN 3 END DESC, id DESC", [3, 4, 2, 1]),
]


def call(app, path, params):
    async def get():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(path, params=params)
    return asyncio.run(get())


def mocked_app():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()
    connection = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 4
    connection.execute.return_value.mappings.return_value = []
    connection.execution_options.return_value.execute.return_value.__enter__.return_value.mappings.return_value = []
    return app, connection


@pytest.mark.parametrize("sort,order,expected", ORDERS)
def test_every_sort_applies_to_all_pages_and_export(sort, order, expected):
    app, connection = mocked_app()
    params = {"sort": sort, "q": "printer", "updated_from": "2026-12-21", "assignee_id": "unassigned"}
    result = call(app, "/api/v1/tickets", {**params, "page": 2, "page_size": 1})
    assert result.status_code == 200
    assert result.json()["total"] == 4
    list_count, list_rows = connection.execute.call_args_list[-2:]
    assert "ORDER BY" not in str(list_count.args[0])
    assert f"ORDER BY {order}" in str(list_rows.args[0])
    assert list_rows.args[1]["offset"] == 1
    assert "assignee_id IS NULL" in str(list_rows.args[0])
    assert "updated_at >= :updated_from" in str(list_rows.args[0])
    assert call(app, "/api/v1/tickets/export.xlsx", params).status_code == 200
    export_count = connection.execute.call_args
    export_rows = connection.execution_options.return_value.execute.call_args
    assert "ORDER BY" not in str(export_count.args[0])
    assert f"ORDER BY {order}" in str(export_rows.args[0])
    assert "LIMIT" not in str(export_rows.args[0])
    assert list_count.args[1] == export_count.args[1] == export_rows.args[1]
    assert list_count.args[1]["search_text"] == "printer"

    # Run the allowlisted ORDER BY against in-memory fixtures using standard
    # SQL syntax to catch reversed ranks, unstable ties, and NULL placement.
    # Live PostgreSQL/RLS acceptance is separate.
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE tickets (id INTEGER, title TEXT, status TEXT, priority TEXT, updated_at TEXT)")
        db.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?, ?)", [
            (1, "Alpha", "open", "low", "2026-12-21"),
            (2, "alpha", "open", None, "2026-12-21"),
            (3, "Zulu", "closed", "high", "2026-12-22"),
            (4, "Beta", "in_progress", "normal", "2026-12-23"),
        ])
        assert [row[0] for row in db.execute(f"SELECT id FROM tickets ORDER BY {TICKET_LIST_ORDERS[sort]}")] == expected
        paged = [
            db.execute(f"SELECT id FROM tickets ORDER BY {TICKET_LIST_ORDERS[sort]} LIMIT 1 OFFSET ?", (offset,)).fetchone()[0]
            for offset in range(4)
        ]
        assert paged == expected


@pytest.mark.parametrize("path", ["/api/v1/tickets", "/api/v1/tickets/export.xlsx"])
@pytest.mark.parametrize("sort", ["unknown", "priority", "updated_at DESC; DROP TABLE tickets", ""])
def test_invalid_sort_is_rejected_before_database_access(path, sort):
    app, _ = mocked_app()
    assert call(app, path, {"sort": sort}).status_code == 422
    app.state.database.connect.assert_not_called()


def test_default_order_unchanged():
    app, connection = mocked_app()
    assert call(app, "/api/v1/tickets", {}).status_code == 200
    assert "ORDER BY updated_at DESC, id DESC" in str(connection.execute.call_args.args[0])
    assert call(app, "/api/v1/tickets/export.xlsx", {}).status_code == 200
    query = connection.execution_options.return_value.execute.call_args.args[0]
    assert "ORDER BY updated_at DESC, id DESC" in str(query)
