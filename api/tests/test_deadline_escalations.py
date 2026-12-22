import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app.identity import Account, require_account
from app.main import create_app
from app.reminder_worker import run_scheduled_check


@pytest.mark.parametrize("role", ["requester", "agent"])
def test_non_admin_cannot_list_escalations(role):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), role)

    async def attempt():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.get("/api/v1/deadline-escalations")

    assert asyncio.run(attempt()).status_code == 403


def test_worker_reports_reminders_and_escalations_together():
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.one.return_value = (1, 2)

    assert run_scheduled_check(engine) == (1, 2)
    sql = str(connection.execute.call_args.args[0])
    assert "run_scheduled_deadline_reminders()" in sql
    assert "run_scheduled_deadline_escalations()" in sql
