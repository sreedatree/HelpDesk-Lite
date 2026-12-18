import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException

from app import tickets
from app.identity import Account, require_account
from app.main import create_app

AGENT = Account(UUID(int=1), "agent")
TICKET = UUID(int=2)


def test_priority_change_records_previous_and_new_priority(monkeypatch):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "status": "open", "version": 1, "priority": None,
    }
    connection.execute.return_value.scalar_one_or_none.return_value = TICKET
    read_details = MagicMock()
    monkeypatch.setattr(tickets, "read_ticket_detail", read_details)

    change = tickets.PriorityChange(version=1, priority="high")
    assert tickets.change_ticket_priority(engine, AGENT, TICKET, change) is read_details.return_value
    audit = connection.execute.call_args_list[-1]
    assert "'ticket_priority_changed'" in str(audit.args[0])
    assert audit.args[1] == {"actor": AGENT.id, "ticket_id": TICKET, "old": None, "new": "high"}


@pytest.mark.parametrize("status, version", [("closed", 1), ("open", 2)])
def test_closed_or_stale_ticket_cannot_be_reprioritized(status, version):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "status": status, "version": version, "priority": "normal",
    }
    with pytest.raises(HTTPException) as failure:
        tickets.change_ticket_priority(engine, AGENT, TICKET, tickets.PriorityChange(version=1, priority="high"))
    assert failure.value.status_code == 409
    assert connection.execute.call_count == 2


def test_requester_cannot_set_priority():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=3), "requester")

    async def attempt():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.patch(f"/api/v1/tickets/{TICKET}", json={"version": 1, "priority": "high"})

    assert asyncio.run(attempt()).status_code == 403
