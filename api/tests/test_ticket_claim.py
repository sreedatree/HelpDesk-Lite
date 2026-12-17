import asyncio
from unittest.mock import MagicMock, Mock
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException

from app.identity import Account, require_account
from app.main import create_app
from app.tickets import claim_open_ticket

AGENT = Account(UUID("10000000-0000-4000-8000-000000000003"), "agent")
TICKET = UUID("50000000-0000-4000-8000-000000000003")


@pytest.mark.parametrize(("visible", "expected"), [(None, 404), (1, 409)])
def test_failed_claim_does_not_write_audit_record(visible, expected):

    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    identity_result, claim_result, visibility_result = Mock(), Mock(), Mock()
    claim_result.mappings.return_value.one_or_none.return_value = None
    visibility_result.scalar_one_or_none.return_value = visible
    connection.execute.side_effect = [identity_result, claim_result, visibility_result]

    with pytest.raises(HTTPException) as failure:
        claim_open_ticket(engine, AGENT, TICKET, 1)

    assert failure.value.status_code == expected
    assert connection.execute.call_count == 3
    assert connection.execute.call_args_list[1].args[1] == {
        "agent": AGENT.id, "ticket_id": TICKET, "version": 1,
    }


def test_requester_cannot_claim_ticket():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")

    async def attempt():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.post(f"/api/v1/tickets/{TICKET}/claim", json={"version": 1})

    assert asyncio.run(attempt()).status_code == 403
