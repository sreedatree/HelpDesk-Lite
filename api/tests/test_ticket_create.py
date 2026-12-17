import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import pytest

from app import tickets
from app.identity import Account, require_account
from app.main import create_app

REQUESTER = Account(UUID("10000000-0000-4000-8000-000000000001"), "requester")
CATEGORY = "d216d463-ffff-486f-ae39-9fd066021803"
TICKET = UUID("50000000-0000-4000-8000-000000000003")
PAYLOAD = {
    "request_id": "60000000-0000-4000-8000-000000000003",
    "category_id": CATEGORY,
    "title": "  Wi-Fi is offline again  ",
    "description": "Cannot connect.",
    "impact": "blocked",
}


@pytest.mark.parametrize("created", [True, False])
def test_submit_ticket_response_and_server_identity(monkeypatch, created):
    app = create_app()
    app.state.database = object()
    app.dependency_overrides[require_account] = lambda: REQUESTER
    now = datetime.now(timezone.utc)
    detail = tickets.TicketDetail(
        id=TICKET, title=PAYLOAD["title"].strip(), description=PAYLOAD["description"],
        impact="blocked", status="open", priority=None, category_id=UUID(CATEGORY),
        team_id=UUID("40000000-0000-4000-8000-000000000001"),
        requester_id=REQUESTER.id, assignee_id=None, created_at=now, updated_at=now, version=1,
    )
    create = MagicMock(return_value=(detail, created))
    monkeypatch.setattr(tickets, "create_ticket", create)

    async def submit():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            valid = await client.post("/api/v1/tickets", json=PAYLOAD)
            forged = await client.post("/api/v1/tickets", json={**PAYLOAD, "requester_id": str(TICKET)})
            return valid, forged

    valid, forged = asyncio.run(submit())
    assert valid.status_code == (201 if created else 200)
    assert valid.headers["location"] == f"/api/v1/tickets/{TICKET}"
    assert valid.json()["requester_id"] == str(REQUESTER.id)
    assert forged.status_code == 422
    create.assert_called_once()
    _, account, payload = create.call_args.args
    assert account == REQUESTER
    assert payload.title == "Wi-Fi is offline again"


def test_existing_request_id_with_changed_payload_returns_conflict(monkeypatch):
    engine = MagicMock()
    monkeypatch.setattr(tickets, "find_submission", lambda *_: {"original_submission": {"title": "Different"}})
    with pytest.raises(tickets.HTTPException) as error:
        tickets.create_ticket(engine, REQUESTER, tickets.TicketCreate.model_validate(PAYLOAD))
    assert error.value.status_code == 409
