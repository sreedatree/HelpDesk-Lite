import asyncio
from unittest.mock import Mock

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app import main


@pytest.mark.parametrize(
    ("database_state", "expected_code", "expected_status"),
    [
        ("missing", 503, "unavailable"),
        ("offline", 503, "unavailable"),
        ("online", 200, "ready"),
    ],
)
def test_readiness(monkeypatch, database_state, expected_code, expected_status):
    engine = Mock()
    build_engine = Mock(return_value=engine)
    check_database = Mock()
    if database_state == "missing":
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/helpdesk")
    if database_state == "offline":
        check_database.side_effect = OperationalError(None, None, RuntimeError("private failure"))

    monkeypatch.setattr(main, "build_engine", build_engine)
    monkeypatch.setattr(main, "check_database", check_database)

    async def get_statuses():
        async with main.lifespan(main.app):
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.get("/ready"), await client.get("/health")

    ready, health = asyncio.run(get_statuses())

    assert ready.status_code == expected_code
    assert ready.json() == {"status": expected_status}
    assert health.status_code == 200
    if database_state == "missing":
        check_database.assert_not_called()
        engine.dispose.assert_not_called()
    else:
        check_database.assert_called_once_with(engine)
        engine.dispose.assert_called_once()
