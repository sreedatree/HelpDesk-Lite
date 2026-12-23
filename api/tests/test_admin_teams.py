from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.exc import ProgrammingError

from test_admin_accounts import call, mocked, connection
from app.main import create_app
from app import dev

BASE = "/api/v1/admin/teams"
TEAM = UUID(int=40)
USER = UUID(int=50)
DETAIL = f"{BASE}/{TEAM}"
MEMBERS = f"{DETAIL}/members"
MEMBER = f"{MEMBERS}/{USER}"
AUDIT = f"{DETAIL}/audit"
ROW = {"id": TEAM, "name": "Network", "is_active": True, "version": 2}
CHANGE = {"name": "Network", "is_active": True, "version": 1}
MEMBERSHIP = {"version": 1, "is_member": True}
ROUTES = [(BASE,"GET",None),(BASE,"POST",{"name":"Network"}),(DETAIL,"PATCH",CHANGE),
          (MEMBERS,"GET",None),(MEMBER,"PATCH",MEMBERSHIP),(AUDIT,"GET",None)]


@pytest.mark.parametrize("role,status", [(None,401),("requester",403),("agent",403)])
def test_denied(role,status):
    app = create_app() if role is None else mocked(role)
    for path,method,payload in ROUTES:
        assert call(app,path,method,json=payload).status_code == status
    if role:
        app.state.database.begin.assert_not_called()


def test_directory():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [ROW]*26
    result = call(app,BASE,params={"q":" Network ","page":2})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert len(result.json()["items"]) == 25 and result.json()["has_next"]
    sql,params = conn.execute.call_args.args
    assert "list_admin_teams" in str(sql)
    assert params == {"page":2,"q":"Network"}


@pytest.mark.parametrize("path,method,payload,function,params,status", [
    (BASE,"POST",{"name":" Network "},"admin_save_team",{"name":"Network"},201),
    (DETAIL,"PATCH",CHANGE,"admin_save_team",{"team":TEAM,**CHANGE},200),
    (MEMBER,"PATCH",MEMBERSHIP,"admin_change_team_member",{"team":TEAM,"user":USER,**MEMBERSHIP},200),
    (MEMBER,"PATCH",{**MEMBERSHIP,"is_member":False},"admin_change_team_member",{"team":TEAM,"user":USER,"version":1,"is_member":False},200),
])
def test_atomic_write(path,method,payload,function,params,status):
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.one.return_value = ROW
    response = call(app,path,method,json=payload)
    assert response.status_code == status
    assert response.json()["version"] == 2
    assert response.headers["cache-control"] == "no-store"
    sql,args = conn.execute.call_args.args
    assert function in str(sql) and args == params


def test_roster_and_audit():
    app = mocked()
    conn = connection(app)
    conn.execute.return_value.mappings.return_value.all.return_value = [
        {"id":USER,"name":"Jo","role":"agent","is_active":False,"verified_email":"hidden"}]
    result = call(app,MEMBERS)
    assert result.status_code == 200
    assert result.json()["items"] == [{"id":str(USER),"name":"Jo","role":"agent","is_active":False}]
    conn.execute.return_value.mappings.return_value.all.return_value = [
        {"id":TEAM,"actor_id":USER,"actor_name":"Ari","action":"member_added",
         "details":{"user_id":str(USER),"name":"Jo"},"occurred_at":datetime.now(timezone.utc)}]
    result = call(app,AUDIT,params={"page":2})
    assert result.status_code == 200 and result.json()["items"][0]["action"] == "member_added"
    assert conn.execute.call_args.args[1] == {"team":TEAM,"page":2}


@pytest.mark.parametrize("path,method,payload",[
    (BASE,"POST",{"name":""}), (BASE,"POST",{"name":"  "}), (BASE,"POST",{"name":"x"*121}),
    (BASE,"POST",{"name":"a\u0000b"}), (BASE,"POST",{"name":"Test","is_active":False}),
    (DETAIL,"PATCH",{**CHANGE,"version":"1"}), (DETAIL,"PATCH",{**CHANGE,"version":0}),
    (DETAIL,"PATCH",{**CHANGE,"is_active":1}), (MEMBER,"PATCH",{"version":1,"is_member":"true"}),
    (MEMBER,"PATCH",{**MEMBERSHIP,"actor_id":str(USER)}),
])
def test_invalid_payload(path,method,payload):
    app = mocked()
    assert call(app,path,method,json=payload).status_code == 422
    app.state.database.begin.assert_not_called()


@pytest.mark.parametrize("code,status",[("P0231",403),("P0241",404),("P0242",409),("P0243",409),
    ("P0244",422),("23505",409),("22023",422),("40001",409),("40P01",409),("42883",503)])
def test_database_error(code,status):
    app = mocked()
    connection(app).execute.side_effect = [None,ProgrammingError("stmt",{},SimpleNamespace(sqlstate=code))]
    assert call(app,DETAIL,"PATCH",json=CHANGE).status_code == status


def test_missing_database_and_swagger():
    app = mocked()
    app.state.database = None
    for path,method,payload in ROUTES:
        assert call(app,path,method,json=payload).status_code == 503
    schema = dev.create_local_app({"Ari":"test"}).openapi()
    for path, method in [(BASE,"get"),(BASE,"post"),(BASE+"/{team_id}","patch"),
                         (BASE+"/{team_id}/members","get"),(BASE+"/{team_id}/members/{user_id}","patch"),
                         (BASE+"/{team_id}/audit","get")]:
        assert schema["paths"][path][method]["security"] == [{"LocalBearer":[]}]
