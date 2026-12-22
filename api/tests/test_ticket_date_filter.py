import asyncio
from datetime import date, datetime, timezone
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import ticket_list_filters

UTC = timezone.utc


@pytest.mark.parametrize("start,end,expected", [
    (date(2026, 12, 21), None, {"updated_from": datetime(2026, 12, 21, tzinfo=UTC)}),
    (None, date(2026, 12, 21), {"updated_until": datetime(2026, 12, 22, tzinfo=UTC)}),
    (date(2026, 12, 21), date(2026, 12, 21), {
        "updated_from": datetime(2026, 12, 21, tzinfo=UTC),
        "updated_until": datetime(2026, 12, 22, tzinfo=UTC),
    }),
    (None, date(2028, 2, 29), {"updated_until": datetime(2028, 3, 1, tzinfo=UTC)}),
    (None, date(2026, 12, 31), {"updated_until": datetime(2027, 1, 1, tzinfo=UTC)}),
    (None, None, {}),
])
def test_date_filter_bounds(start, end, expected):
    predicate, params = ticket_list_filters(None, False, None, updated_from=start, updated_to=end)
    assert params == expected
    assert ("updated_at >= :updated_from" in predicate) == (start is not None)
    assert ("updated_at < :updated_until" in predicate) == (end is not None)


def request(app, path, params):
    async def get():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(path, params=params)
    return asyncio.run(get())


def app_with_database():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()
    connection = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 0
    connection.execute.return_value.mappings.return_value = []
    connection.execution_options.return_value.execute.return_value.__enter__.return_value.mappings.return_value = []
    return app, connection


def test_date_range_shared_by_list_count_page_and_export():
    app, connection = app_with_database()
    params = {
        "updated_from": "2026-12-21", "updated_to": "2026-12-21",
        "status": "open", "priority": "high", "q": "printer",
        "team_id": str(UUID(int=2)), "category_id": str(UUID(int=3)),
        "requester_id": str(UUID(int=4)), "assignee_id": "unassigned",
        "overdue_only": "true",
    }
    response = request(app, "/api/v1/tickets", {**params, "page": 2, "page_size": 10})
    assert response.status_code == 200
    list_count, list_rows = connection.execute.call_args_list[-2:]
    response = request(app, "/api/v1/tickets/export.xlsx", params)
    assert response.status_code == 200
    export_count = connection.execute.call_args
    export_rows = connection.execution_options.return_value.execute.call_args
    predicate = str(list_count.args[0]).partition("WHERE")[2].strip()
    expected = {
        "updated_from": datetime(2026, 12, 21, tzinfo=UTC),
        "updated_until": datetime(2026, 12, 22, tzinfo=UTC),
        "status": "open", "priority": "high", "search_text": "printer",
        "team_id": UUID(int=2), "category_id": UUID(int=3), "requester_id": UUID(int=4),
    }
    assert "assignee_id IS NULL" in predicate
    for call in (list_count, list_rows, export_count, export_rows):
        sql, bound = call.args
        assert predicate in str(sql)
        assert {k: v for k, v in bound.items() if k not in ("page_size", "offset")} == expected
    assert list_rows.args[1]["offset"] == 10
    assert "LIMIT" not in str(export_rows.args[0])


@pytest.mark.parametrize("path", ["/api/v1/tickets", "/api/v1/tickets/export.xlsx"])
@pytest.mark.parametrize("params", [
    {"updated_from": "2026-02-30"},
    {"updated_to": "not-a-date"},
    {"updated_from": "0"},
    {"updated_to": "2026-12-21T00:00:00Z"},
    {"updated_from": "2026-12-22", "updated_to": "2026-12-21"},
    {"updated_to": "9999-12-31"},
])
def test_invalid_dates_rejected_before_query(path, params):
    app, _ = app_with_database()
    assert request(app, path, params).status_code == 422
    app.state.database.connect.assert_not_called()
