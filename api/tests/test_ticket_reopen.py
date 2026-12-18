import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException

from app import tickets
from app.identity import Account, require_account
from app.main import create_app


REQUESTER = Account(UUID(int=1), "requester")
TICKET = UUID(int=2)


@pytest.mark.parametrize(
    ("sql_results", "expected_status", "message"),
    [
        ([None, None], 404, "Ticket unavailable."),
        ([None, 1], 409, "Only closed tickets can be reopened."),
        ([2], 409, "This ticket changed. Refresh its details first."),
        ([1, None], 409, "The seven-day reopening window has ended."),
    ],
)
def test_rejected_reopening_never_writes_an_audit_record(sql_results, expected_status, message):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.side_effect = sql_results

    with pytest.raises(HTTPException) as failure:
        tickets.reopen_closed_ticket(engine, REQUESTER, TICKET, 1)

    assert failure.value.status_code == expected_status
    assert failure.value.detail == message
    assert all("INSERT INTO" not in str(call.args[0]) for call in connection.execute.call_args_list)


def test_reopen_locks_first_then_uses_strict_deadline_and_records_audit(monkeypatch):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one_or_none.side_effect = [1, TICKET]
    read_details = MagicMock()
    monkeypatch.setattr(tickets, "read_ticket_detail", read_details)

    assert tickets.reopen_closed_ticket(engine, REQUESTER, TICKET, 1) is read_details.return_value

    _, lock, update, audit = [str(call.args[0]) for call in connection.execute.call_args_list]
    assert "FOR UPDATE" in lock
    assert "closed_at + interval '168 hours' > statement_timestamp()" in update
    assert "cycle_no = cycle_no + 1" in update
    assert "'ticket_reopened'" in audit
    read_details.assert_called_once_with(connection, TICKET)


def test_agent_cannot_call_requester_reopen_endpoint():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=3), "agent")

    async def attempt():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.post(f"/api/v1/tickets/{TICKET}/reopen", json={"version": 1})

    assert asyncio.run(attempt()).status_code == 403
