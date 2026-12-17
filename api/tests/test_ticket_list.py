import asyncio

import httpx

from app.main import app


def test_ticket_list_rejects_unverified_identity() -> None:
    async def request_tickets() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.get(
                "/api/v1/tickets",
                headers={"X-User-Id": "10000000-0000-4000-8000-000000000001", "X-Role": "admin"},
            )

    response = asyncio.run(request_tickets())

    assert response.status_code == 401
