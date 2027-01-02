from datetime import datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import MagicMock
import asyncio

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.entra import EntraConfig, EntraVerifier
from app.main import create_app

CONFIG = EntraConfig(uuid4(), uuid4(), uuid4())
OID = uuid4()


@pytest.fixture(scope="module")
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def verifier(key, monkeypatch):
    verifier = EntraVerifier(CONFIG)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    public.update(kid="trusted", issuer=CONFIG.issuer, use="sig")
    mock = MagicMock()
    mock.json.return_value = {"keys": [public]}
    fetch = MagicMock(return_value=mock)
    monkeypatch.setattr("app.entra.httpx.get", fetch)
    return verifier, fetch


def token(key, changes=None, omit=(), headers=None):
    now = datetime.now(timezone.utc)
    claims = dict(iss=CONFIG.issuer, aud=str(CONFIG.api_client), tid=str(CONFIG.tenant),
                  oid=str(OID), azp=str(CONFIG.spa_client), ver="2.0",
                  scp="access_as_user", acct=0, name="Test Student", exp=now+timedelta(minutes=5),
                  nbf=now-timedelta(seconds=5), iat=now-timedelta(seconds=5))
    claims.update(changes or {})
    for field in omit:
        del claims[field]
    return jwt.encode(claims, key, algorithm="RS256", headers=headers or {"kid": "trusted"})


def test_valid_token_uses_fixed_jwks_and_cache(key, verifier):
    checker, fetch = verifier
    assert checker.verify(token(key)) == (OID, "Test Student")
    assert checker.verify(token(key, {"roles": ["admin"], "acct": "0"})) == (OID, "Test Student")
    fetch.assert_called_once_with(CONFIG.jwks_url, timeout=3, follow_redirects=False)


@pytest.mark.parametrize("changes", [
    {"aud": str(uuid4())}, {"aud": [str(CONFIG.api_client)]},
    {"iss": "https://example.invalid"}, {"tid": str(uuid4())},
    {"azp": str(uuid4())}, {"ver": "1.0"}, {"scp": "something_else"},
    {"acct": 1}, {"acct": False}, {"acct": "1"}, {"oid": "not-a-uuid"},
    {"exp": 0}, {"nbf": 9999999999}, {"iat": 9999999999},
])
def test_reject_invalid_claims(key, verifier, changes):
    with pytest.raises(Exception) as exc:
        verifier[0].verify(token(key, changes))
    assert exc.value.status_code == 401


@pytest.mark.parametrize("field", ["tid", "oid", "azp", "scp", "acct", "exp", "nbf", "iat"])
def test_reject_missing_claims(key, verifier, field):
    with pytest.raises(Exception) as exc:
        verifier[0].verify(token(key, omit=(field,)))
    assert exc.value.status_code == 401


def test_bad_signature_and_unknown_key(key, verifier):
    checker, fetch = verifier
    for signed in (token(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
                   token(key, headers={"kid": "unknown"})):
        with pytest.raises(Exception) as exc:
            checker.verify(signed)
        assert exc.value.status_code == 401
    assert fetch.call_count == 1


def test_network_failure_fails_closed(key, verifier):
    verifier[1].side_effect = httpx.ConnectError("offline")
    with pytest.raises(Exception) as exc:
        verifier[0].verify(token(key))
    assert exc.value.status_code == 503


def test_me_role_from_database_not_token(key, verifier):
    app = create_app()
    app.state.entra_auth = verifier[0]
    engine = MagicMock()
    app.state.database = engine
    connection = engine.begin.return_value.__enter__.return_value
    row = connection.execute.return_value.one.return_value
    row.id, row.role, row.is_active = uuid4(), "requester", True
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/v1/me")).status_code == 401
            headers = {"Authorization": "Bearer " + token(key, {"roles": ["admin"]})}
            assert (await client.get("/api/v1/me", headers=headers)).json() == {"id": str(row.id), "role": "requester"}
            row.role = "agent"
            assert (await client.get("/api/v1/me", headers=headers)).json()["role"] == "agent"
            row.is_active = False
            assert (await client.get("/api/v1/me", headers=headers)).status_code == 403
    asyncio.run(exercise())


def test_config_is_opt_in_and_rejects_mixed_mode(monkeypatch):
    monkeypatch.delenv("HELPDESK_AUTH_MODE", raising=False)
    assert EntraConfig.from_environment() is None
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "entra")
    monkeypatch.setenv("DEV_AUTH", "0")
    for name in ("ENTRA_TENANT_ID", "ENTRA_API_CLIENT_ID", "ENTRA_SPA_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError):
        EntraConfig.from_environment()
    for name, value in zip(("ENTRA_TENANT_ID", "ENTRA_API_CLIENT_ID", "ENTRA_SPA_CLIENT_ID"),
                           (CONFIG.tenant, CONFIG.api_client, CONFIG.spa_client)):
        monkeypatch.setenv(name, str(value))
    assert EntraConfig.from_environment() == CONFIG
    monkeypatch.setenv("DEV_AUTH", "1")
    with pytest.raises(RuntimeError):
        EntraConfig.from_environment()


@pytest.mark.parametrize("database_url", [
    None,
    "postgresql+psycopg://helpdesk_app@127.0.0.1/helpdesk_lite",
    "postgresql+psycopg://helpdesk_owner@127.0.0.1/helpdesk_entra_dev",
    "postgresql+psycopg://helpdesk_app@db.example.invalid/helpdesk_entra_dev",
    "postgresql+psycopg://helpdesk_app@127.0.0.1/helpdesk_entra_dev?host=db.example.invalid",
])
def test_entra_startup_rejects_unisolated_database(monkeypatch, database_url):
    from app import main
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "entra")
    monkeypatch.delenv("DEV_AUTH", raising=False)
    monkeypatch.setenv("ENTRA_TENANT_ID", str(CONFIG.tenant))
    monkeypatch.setenv("ENTRA_API_CLIENT_ID", str(CONFIG.api_client))
    monkeypatch.setenv("ENTRA_SPA_CLIENT_ID", str(CONFIG.spa_client))
    if database_url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", database_url)
    build = MagicMock()
    monkeypatch.setattr(main, "build_engine", build)

    async def startup():
        async with main.lifespan(create_app()):
            pytest.fail("Startup must reject unsafe configurations")

    with pytest.raises(RuntimeError, match="Entra"):
        asyncio.run(startup())
    build.assert_not_called()


def test_entra_startup_allows_isolated_development_database(monkeypatch):
    from app import main
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "entra")
    monkeypatch.delenv("DEV_AUTH", raising=False)
    monkeypatch.setenv("ENTRA_TENANT_ID", str(CONFIG.tenant))
    monkeypatch.setenv("ENTRA_API_CLIENT_ID", str(CONFIG.api_client))
    monkeypatch.setenv("ENTRA_SPA_CLIENT_ID", str(CONFIG.spa_client))
    database = "postgresql+psycopg://helpdesk_app@127.0.0.1/helpdesk_entra_dev"
    monkeypatch.setenv("DATABASE_URL", database)
    build = MagicMock()
    monkeypatch.setattr(main, "build_engine", build)

    async def startup():
        application = create_app()
        async with main.lifespan(application):
            assert application.state.entra_auth.config == CONFIG

    asyncio.run(startup())
    build.assert_called_once_with(database)
    build.return_value.dispose.assert_called_once()


@pytest.mark.parametrize("database_url", [
    None,
    "postgresql+psycopg://helpdesk_app:secret@db.example.org/helpdesk_staging",
    "postgresql+psycopg://helpdesk_app:secret@db.example.org/helpdesk_staging?sslmode=require",
    "postgresql+psycopg://helpdesk_app:secret@127.0.0.1/helpdesk_staging?sslmode=verify-full",
    "postgresql+psycopg://helpdesk_owner:secret@db.example.org/helpdesk_staging?sslmode=verify-full",
    "postgresql+psycopg://helpdesk_app:secret@db.example.org/helpdesk_lite?sslmode=verify-full",
])
def test_staging_rejects_unsafe_database(monkeypatch, database_url):
    from app import main
    monkeypatch.setenv("HELPDESK_DEPLOYMENT", "staging")
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "entra")
    monkeypatch.delenv("DEV_AUTH", raising=False)
    for name, value in zip(("ENTRA_TENANT_ID", "ENTRA_API_CLIENT_ID", "ENTRA_SPA_CLIENT_ID"),
                           (CONFIG.tenant, CONFIG.api_client, CONFIG.spa_client)):
        monkeypatch.setenv(name, str(value))
    if database_url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", database_url)
    build = MagicMock()
    monkeypatch.setattr(main, "build_engine", build)
    with pytest.raises(RuntimeError):
        asyncio.run(_startup(main))
    build.assert_not_called()


async def _startup(main):
    async with main.lifespan(create_app()):
        pass


def test_staging_requires_auth_and_accepts_restricted_tls_database(monkeypatch):
    from app import main
    monkeypatch.setenv("HELPDESK_DEPLOYMENT", "staging")
    monkeypatch.delenv("DEV_AUTH", raising=False)
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "disabled")
    database = "postgresql+psycopg://helpdesk_app:secret@db.example.org/helpdesk_staging?sslmode=verify-full"
    monkeypatch.setenv("DATABASE_URL", database)
    with pytest.raises(RuntimeError, match="Staging requires Microsoft"):
        asyncio.run(_startup(main))
    monkeypatch.setenv("HELPDESK_AUTH_MODE", "entra")
    for name, value in zip(("ENTRA_TENANT_ID", "ENTRA_API_CLIENT_ID", "ENTRA_SPA_CLIENT_ID"),
                           (CONFIG.tenant, CONFIG.api_client, CONFIG.spa_client)):
        monkeypatch.setenv(name, str(value))
    build = MagicMock()
    monkeypatch.setattr(main, "build_engine", build)
    async def startup():
        application = create_app()
        async with main.lifespan(application):
            assert application.state.deployment == "staging"
    asyncio.run(startup())
    build.assert_called_once_with(database)
