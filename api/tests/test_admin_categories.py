from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.exc import ProgrammingError

from test_admin_accounts import call, mocked, connection
from app.main import create_app
from app import dev

BASE = "/api/v1/admin/categories"
CATEGORY = UUID(int=60)
TEAM = UUID(int=40)
DETAIL = f"{BASE}/{CATEGORY}"
AUDIT = f"{DETAIL}/audit"
OPTIONS = f"{BASE}/routing-teams"
ROW = {"id": CATEGORY, "name": "Software", "team_id": TEAM, "team_name": "Network",
       "team_active": True, "is_active": True, "version": 2}
CREATE = {"name": "Software", "team_id": str(TEAM)}
CHANGE = {**CREATE, "is_active": True, "version": 1}
ROUTES = [(BASE, "GET", None), (BASE, "POST", CREATE), (DETAIL, "PATCH", CHANGE),
          (OPTIONS, "GET", None), (AUDIT, "GET", None)]


@pytest.mark.parametrize("role,status", [(None,401), ("requester",403), ("agent",403)])
def test_denied(role, status):
    app = create_app() if role is None else mocked(role)
    for path, method, payload in ROUTES:
        assert call(app, path, method, json=payload).status_code == status
    if role:
        app.state.database.begin.assert_not_called()


def test_directory_includes_routing_and_inactive_categories():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [{**ROW, "is_active": False}] * 26
    result = call(app, BASE, params={"q": " Software ", "page": 2})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert len(result.json()["items"]) == 25 and result.json()["has_next"]
    assert result.json()["items"][0]["team_id"] == str(TEAM)
    assert not result.json()["items"][0]["is_active"]
    sql, params = conn.execute.call_args.args
    assert "list_admin_categories" in str(sql)
    assert params == {"page": 2, "q": "Software"}


@pytest.mark.parametrize("path,method,payload,params,status", [
    (BASE, "POST", {**CREATE, "name": " Software "}, {"name": "Software", "team_id": TEAM}, 201),
    (DETAIL, "PATCH", CHANGE, {"category": CATEGORY, "name": "Software", "team_id": TEAM, "is_active": True, "version": 1}, 200),
    (DETAIL, "PATCH", {**CHANGE, "is_active": False}, {"category": CATEGORY, "name": "Software", "team_id": TEAM, "is_active": False, "version": 1}, 200),
])
def test_atomic_write(path, method, payload, params, status):
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.one.return_value = ROW
    response = call(app, path, method, json=payload)
    assert response.status_code == status and response.json()["version"] == 2
    assert response.headers["cache-control"] == "no-store"
    sql, args = conn.execute.call_args.args
    assert "admin_save_category" in str(sql) and args == params


def test_active_team_options_and_audit():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [{"id": TEAM, "name": "Network"}]
    result = call(app, OPTIONS)
    assert result.status_code == 200 and result.json() == [{"id": str(TEAM), "name": "Network"}]
    assert "list_category_routing_teams" in str(conn.execute.call_args.args[0])
    conn.execute.return_value.mappings.return_value.all.return_value = [
        {"id": CATEGORY, "actor_id": TEAM, "actor_name": "Ari", "action": "updated",
         "details": {"from": {"team_name": "Hardware"}, "to": {"team_name": "Network"}},
         "occurred_at": datetime.now(timezone.utc)}]
    result = call(app, AUDIT, params={"page": 2})
    assert result.status_code == 200 and result.json()["items"][0]["details"]["to"]["team_name"] == "Network"
    assert conn.execute.call_args.args[1] == {"category": CATEGORY, "page": 2}


@pytest.mark.parametrize("path,method,payload", [
    (BASE,"POST", {**CREATE, "name": ""}), (BASE,"POST", {**CREATE, "name": "  "}),
    (BASE,"POST", {**CREATE, "name": "x"*121}), (BASE,"POST", {**CREATE, "name": "a\u0000b"}),
    (BASE,"POST", {**CREATE, "team_id": "invalid"}), (BASE,"POST", {"name": "Software"}),
    (BASE,"POST", {**CREATE, "is_active": False}), (DETAIL,"PATCH", {**CHANGE, "version": "1"}),
    (DETAIL,"PATCH", {**CHANGE, "version": 0}), (DETAIL,"PATCH", {**CHANGE, "is_active": 1}),
    (DETAIL,"PATCH", {**CHANGE, "actor_id": str(TEAM)}),
])
def test_invalid_payload(path, method, payload):
    app = mocked()
    assert call(app, path, method, json=payload).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("code,status", [("P0231",403), ("P0251",404), ("P0252",409), ("P0253",422),
    ("23505",409), ("22023",422), ("40001",409), ("40P01",409), ("42883",503)])
def test_database_error(code, status):
    app = mocked()
    connection(app).execute.side_effect = [None, ProgrammingError("stmt", {}, SimpleNamespace(sqlstate=code))]
    assert call(app, DETAIL, "PATCH", json=CHANGE).status_code == status


def test_missing_database_and_swagger():
    app = mocked()
    app.state.database = None
    for path, method, payload in ROUTES:
        assert call(app, path, method, json=payload).status_code == 503
    schema = dev.create_local_app({"Ari": "test"}).openapi()
    for path, method in [(BASE,"get"), (BASE,"post"), (BASE+"/{category_id}","patch"),
                         (OPTIONS,"get"), (BASE+"/{category_id}/audit","get")]:
        assert schema["paths"][path][method]["security"] == [{"LocalBearer":[]}]
