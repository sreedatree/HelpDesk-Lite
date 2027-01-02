import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import ProgrammingError

from app import dev
from app.identity import Account, require_account
from app.main import create_app

ADMIN = UUID(int=1)
TARGET = UUID(int=2)
BASE = "/api/v1/admin/accounts"
DETAIL = f"{BASE}/{TARGET}"
AUDIT = f"{DETAIL}/audit"
CHANGE = {"version": 1, "role": "agent", "is_active": True}
ROW = {"id": TARGET, "name": "Maya", "role": "agent", "is_active": True, "version": 2}


def call(app, path=BASE, method="GET", **kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(request())


def mocked(role="admin"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(ADMIN, role)
    app.state.database = MagicMock()
    return app


def connection(app):
    return app.state.database.begin.return_value.__enter__.return_value


@pytest.mark.parametrize("role,status", [(None, 401), ("requester", 403), ("agent", 403)])
def test_access_denied(role, status):
    app = create_app() if role is None else mocked(role)
    assert call(app).status_code == status
    assert call(app, DETAIL, "PATCH", json=CHANGE).status_code == status
    assert call(app, AUDIT).status_code == status
    if role:
        app.state.database.begin.assert_not_called()


def test_directory_paging_and_no_identity_secrets():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [dict(ROW, verified_email="not in response", entra_oid=ADMIN)] * 26
    response = call(app, params={"q": " Maya ", "page": 2})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert len(response.json()["items"]) == 25 and response.json()["has_next"]
    assert response.json()["items"][0] == dict(ROW, id=str(TARGET))
    sql, params = conn.execute.call_args.args
    assert "public.list_admin_accounts" in str(sql)
    assert params == {"page": 2, "q": "Maya"}
    assert conn.execute.call_args_list[1].args[1] == {"user_id": str(ADMIN), "role": "admin"}


def test_change_uses_single_atomic_function():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.one.return_value = ROW
    response = call(app, DETAIL, "PATCH", json=CHANGE)
    assert response.status_code == 200 and response.json()["version"] == 2
    assert response.headers["cache-control"] == "no-store"
    sql, params = conn.execute.call_args.args
    assert "public.admin_change_account" in str(sql)
    assert params == {"target": TARGET, **CHANGE}


def test_audit_snapshots_and_boolean_values():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [{
        "id": UUID(int=3), "actor_id": ADMIN, "actor_name": "Ari", "target_id": TARGET,
        "target_name": "Maya", "changed_fields": {"role": {"from": "requester", "to": "agent"},
        "is_active": {"from": True, "to": False}}, "occurred_at": datetime.now(timezone.utc)}]
    response = call(app, AUDIT)
    assert response.status_code == 200
    assert response.json()["items"][0]["changed_fields"]["is_active"] == {"from": True, "to": False}
    assert response.json()["has_next"] is False


@pytest.mark.parametrize("payload", [{}, {**CHANGE, "role": "owner"}, {**CHANGE, "version": "1"},
    {**CHANGE, "version": True}, {**CHANGE, "version": 0}, {**CHANGE, "is_active": "true"},
    {**CHANGE, "is_active": 1}, {**CHANGE, "actor_id": str(ADMIN)}, {**CHANGE, "display_name": "Other"}])
def test_strict_write_validation(payload):
    app = mocked()
    assert call(app, DETAIL, "PATCH", json=payload).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("params", [{"page": 0}, {"page": 2147483648}, {"q": "x" * 121}])
def test_directory_query_validation(params):
    app = mocked()
    assert call(app, params=params).status_code == 422


@pytest.mark.parametrize("code,status", [("P0231", 403), ("P0232", 404), ("P0233", 409), ("P0234", 409),
    ("40001", 409), ("40P01", 409), ("22023", 422), ("42883", 503)])
def test_database_rejections(code, status):
    app = mocked()
    connection(app).execute.side_effect = [MagicMock(), ProgrammingError("stmt", {}, SimpleNamespace(sqlstate=code))]
    response = call(app, DETAIL, "PATCH", json=CHANGE)
    assert response.status_code == status
    if code == "P0234":
        assert "last active administrator" in response.json()["detail"]


def test_missing_database():
    app = mocked()
    app.state.database = None
    assert call(app).status_code == 503
    assert call(app, DETAIL, "PATCH", json=CHANGE).status_code == 503
    assert call(app, AUDIT).status_code == 503


def test_local_token_uses_current_db_role_and_activation():
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value
    row = conn.execute.return_value.one_or_none
    maya = dev.FIXTURES["Maya"]
    row.return_value = SimpleNamespace(role="requester", is_active=True)
    assert dev.load_local_account(engine, maya).role == "requester"
    row.return_value = SimpleNamespace(role="admin", is_active=True)
    assert dev.load_local_account(engine, maya).role == "admin"
    row.return_value = SimpleNamespace(role="admin", is_active=False)
    with pytest.raises(HTTPException) as failure:
        dev.load_local_account(engine, maya)
    assert failure.value.status_code == 403
    row.return_value = SimpleNamespace(role="agent", is_active=True)
    assert dev.load_local_account(engine, maya).role == "agent"
    assert dev.load_local_account(engine, dev.FIXTURES["Ari"]).role == "agent"
    with pytest.raises(HTTPException):
        dev.load_local_account(engine, UUID(int=123))


def test_local_swagger_security():
    schema = dev.create_local_app({"Ari": "test"}).openapi()
    for route, method in [(BASE, "get"), (BASE + "/{account_id}", "patch"), (BASE + "/{account_id}/audit", "get")]:
        assert schema["paths"][route][method]["security"] == [{"LocalBearer": []}]


def test_bootstrap_audit_has_no_impersonated_app_actor():
    app = mocked()
    connection(app).execute.return_value.mappings.return_value.all.return_value = [{
        "id": UUID(int=4), "actor_id": None, "actor_name": "Database owner bootstrap",
        "target_id": TARGET, "target_name": "Test member",
        "changed_fields": {"role": {"from": "requester", "to": "admin"}},
        "occurred_at": datetime.now(timezone.utc)}]
    response = call(app, AUDIT)
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["actor_id"] is None
    assert item["actor_name"] == "Database owner bootstrap"


def test_no_http_bootstrap_endpoint_exists():
    assert not any("bootstrap" in path for path in create_app().openapi()["paths"])
