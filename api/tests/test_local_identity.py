import asyncio

import httpx

from app import dev, tickets
from app.identity import Account


def test_local_tokens_map_to_different_accounts(monkeypatch):
    application = dev.create_local_app({"Maya": "token-maya", "Leo": "token-leo", "Jo": "token-jo"})
    application.state.database = object()
    selected = []

    def ticket_page(engine, account, status, page, page_size, *, overdue_only, q, priority, team_id, category_id, requester_id, assignee_id, updated_from, updated_to, sort):
        selected.append((account.id, account.role, q, priority))
        return tickets.TicketPage(items=[], total=0, page=page, page_size=page_size)

    def load_account(engine, account_id):
        return Account(account_id, "agent" if account_id == dev.FIXTURES["Jo"] else "requester")

    monkeypatch.setattr(dev, "load_local_account", load_account)
    monkeypatch.setattr(tickets, "read_ticket_page", ticket_page)

    async def exercise():
        transport = httpx.ASGITransport(app=application, client=("127.0.0.1", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            for token, expected in [("wrong", 401), ("token-maya", 200), ("token-leo", 200), ("token-jo", 200)]:
                response = await client.get(
                    "/api/v1/tickets", headers={"Authorization": f"Bearer {token}"}, params={"q": "printer", "priority": "high"},
                )
                assert response.status_code == expected

            response = await client.get(
                "/api/v1/tickets", headers={"Authorization": "Bearer token-maya"}, params={"q": "x" * 121},
            )
            assert response.status_code == 422

            response = await client.get("/api/v1/me", headers={"Authorization": "Bearer token-jo"})
            assert response.json() == {"id": str(dev.FIXTURES["Jo"]), "role": "agent"}
            response = await client.post(
                "/api/v1/tickets",
                headers={"Authorization": "Bearer token-jo"},
                json={
                    "title": "Printer trouble",
                    "description": "The lab printer stopped.",
                    "impact": "blocked",
                    "category_id": "d216d463-ffff-486f-ae39-9fd066021804",
                    "request_id": "c0926c7f-f99c-49ea-8178-def163ea203a",
                },
            )
            assert response.status_code == 403


        remote = httpx.ASGITransport(app=application, client=("192.0.2.1", 1234))
        async with httpx.AsyncClient(transport=remote, base_url="http://127.0.0.1") as client:
            response = await client.get("/api/v1/tickets", headers={"Authorization": "Bearer token-maya"})
            assert response.status_code == 403

    asyncio.run(exercise())
    assert selected == [
        (dev.FIXTURES["Maya"], "requester", "printer", "high"),
        (dev.FIXTURES["Leo"], "requester", "printer", "high"),
        (dev.FIXTURES["Jo"], "agent", "printer", "high"),
    ]
    operation = application.openapi()["paths"]["/api/v1/tickets"]["get"]
    assert operation["security"] == [{"LocalBearer": []}]
