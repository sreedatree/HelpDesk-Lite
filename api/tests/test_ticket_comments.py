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

TICKET = UUID(int=10)
KEY = UUID(int=11)
PATH = f"/api/v1/tickets/{TICKET}/comments"
REPLY = {"id": UUID(int=12), "author_name": "Maya", "author_role": "requester",
         "body": "A public reply", "created_at": datetime(2026, 12, 22, tzinfo=timezone.utc)}


def call(app, method="GET", **kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, PATH, **kwargs)
    return asyncio.run(request())


def mocked(role="requester"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), role)
    app.state.database = MagicMock()
    return app


@pytest.mark.parametrize("role", ["requester", "agent", "admin"])
def test_comment_list_uses_scoped_parent_and_paginates(role):
    app = mocked(role)
    connection = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.return_value = TICKET
    connection.execute.return_value.mappings.return_value.all.return_value = [REPLY] * 26
    response = call(app, params={"page": 2})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 25
    assert response.json()["has_next"] is True
    sql, params = connection.execute.call_args.args
    assert "ORDER BY created_at DESC, id DESC" in str(sql)
    assert params == {"ticket_id": TICKET, "limit": 26, "offset": 25}
    assert connection.execute.call_args_list[1].args[1]["role"] == role


def test_hidden_parent_returns_404_before_reading_comments():
    app = mocked()
    connection = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.return_value = None
    assert call(app).status_code == 404
    assert "FROM public.tickets" in str(connection.execute.call_args.args[0])


@pytest.mark.parametrize("created,status", [(True, 201), (False, 200)])
def test_post_uses_server_owned_writer_and_retry_key(created, status):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one.return_value = {**REPLY, "created": created}
    response = call(app, "POST", json={"request_id": str(KEY), "body": " A public reply "})
    assert response.status_code == status
    assert response.json()["body"] == REPLY["body"]
    assert "created" not in response.json()
    sql, params = connection.execute.call_args.args
    assert "public.add_public_ticket_comment" in str(sql)
    assert params == {"ticket_id": TICKET, "request_id": KEY, "body": REPLY["body"]}
    assert connection.execute.call_args_list[0].args[1]["user_id"] == str(UUID(int=1))


@pytest.mark.parametrize("data", [
    {"body": "hello"}, {"request_id": str(KEY), "body": " "},
    {"request_id": str(KEY), "body": "a" * 5001},
    {"request_id": str(KEY), "body": "a\0b"},
    {"request_id": str(KEY), "body": "hello", "author_id": str(UUID(int=2))},
    {"request_id": str(KEY), "body": "hello", "is_internal": True},
])
def test_rejects_invalid_or_forged_fields(data):
    app = mocked()
    assert call(app, "POST", json=data).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("code,status", [("P0191", 404), ("P0192", 409), ("P0193", 403),
                                       ("P0194", 409), ("22023", 422), ("42883", 503)])
def test_writer_errors_map_to_safe_http_responses(code, status):
    app = mocked()
    connection = app.state.database.begin.return_value.__enter__.return_value
    connection.execute.side_effect = [MagicMock(), ProgrammingError("stmt", {}, SimpleNamespace(sqlstate=code))]
    response = call(app, "POST", json={"request_id": str(KEY), "body": "hello"})
    assert response.status_code == status


def test_both_routes_require_authentication():
    app = create_app()
    assert call(app).status_code == 401
    assert call(app, "POST", json={"request_id": str(KEY), "body": "hello"}).status_code == 401
