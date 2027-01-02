import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from sqlalchemy.engine import Engine

from app.identity import Account, require_account
from app.main import create_app

PATH = "/api/v1/me/preferences"
DEFAULTS = {"theme": "system", "density": "comfortable", "sidebar_collapsed": False}


def request(app, method="GET", data=None):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            return await client.request(method, PATH, json=data)
    return asyncio.run(run())


@pytest.fixture
def setup():
    app = create_app()
    app.state.database = MagicMock(spec=Engine)
    connection = app.state.database.begin.return_value.__enter__.return_value
    return app, connection


def test_requires_authentication(setup):
    app, _ = setup
    assert request(app).status_code == 401
    assert request(app, "PATCH", {"theme": "dark"}).status_code == 401
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("role", ["requester", "agent", "admin"])
def test_missing_row_gets_defaults_without_write(setup, role):
    app, connection = setup
    account = Account(UUID(int=1), role)
    app.dependency_overrides[require_account] = lambda: account
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = None
    response = request(app)
    assert response.json() == DEFAULTS
    assert response.headers["cache-control"] == "no-store"
    assert connection.execute.call_args.args[1] == {"user_id": account.id}
    assert "SELECT" in str(connection.execute.call_args.args[0])


@pytest.mark.parametrize("data", [{}, {"theme": "purple"}, {"density": "tiny"}, {"sidebar_collapsed": "yes"},
                                  {"theme": None}, {"theme": "dark", "user_id": str(UUID(int=2))}])
def test_invalid_or_cross_account_input_rejected(setup, data):
    app, _ = setup
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "admin")
    assert request(app, "PATCH", data).status_code == 422
    app.state.database.begin.assert_not_called()


def test_patch_uses_authenticated_id_and_preserves_omitted_fields(setup):
    app, connection = setup
    account = Account(UUID(int=1), "requester")
    app.dependency_overrides[require_account] = lambda: account
    updated = {"theme": "dark", "density": "compact", "sidebar_collapsed": True}
    connection.execute.return_value.mappings.return_value.one.return_value = updated
    response = request(app, "PATCH", {"theme": "dark"})
    assert response.json() == updated
    assert response.headers["cache-control"] == "no-store"
    assert connection.execute.call_args.args[1] == {"user_id": account.id, "theme": "dark", "density": None, "sidebar_collapsed": None}
    assert "ON CONFLICT (user_id) DO UPDATE" in str(connection.execute.call_args.args[0])


def test_storage_unavailable(setup):
    app, _ = setup
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "agent")
    app.state.database = None
    assert request(app).status_code == 503
    assert request(app, "PATCH", {"theme": "dark"}).status_code == 503
