import asyncio

import httpx

from app import dev, tickets
from app.identity import Account


def test_local_tokens_map_to_different_requesters(monkeypatch):
    application = dev.create_local_app({"Maya": "token-maya", "Leo": "token-leo"})
    application.state.database = object()
    selected = []

    def ticket_page(engine, account, status, page, page_size):
        selected.append(account.id)
        return tickets.TicketPage(items=[], total=0, page=page, page_size=page_size)

    monkeypatch.setattr(dev, "load_requester", lambda engine, account_id: Account(account_id, "requester"))
    monkeypatch.setattr(tickets, "read_ticket_page", ticket_page)

    async def exercise():
        transport = httpx.ASGITransport(app=application, client=("127.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            for token, expected in [("wrong", 401), ("token-maya", 200), ("token-leo", 200)]:
                response = await client.get("/api/v1/tickets", headers={"Authorization": f"Bearer {token}"})
                assert response.status_code == expected

        remote = httpx.ASGITransport(app=application, client=("192.0.2.1", 1234))
        async with httpx.AsyncClient(transport=remote, base_url="http://127.0.0.1") as client:
            response = await client.get("/api/v1/tickets", headers={"Authorization": "Bearer token-maya"})
            assert response.status_code == 403

    asyncio.run(exercise())
    assert selected == [dev.FIXTURES["Maya"], dev.FIXTURES["Leo"]]
    operation = application.openapi()["paths"]["/api/v1/tickets"]["get"]
    assert operation["security"] == [{"LocalBearer": []}]
