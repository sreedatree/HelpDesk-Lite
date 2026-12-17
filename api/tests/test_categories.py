import asyncio
from unittest.mock import MagicMock
from uuid import UUID

import httpx

from app.identity import Account, require_account
from app.main import create_app


def test_categories_requires_sign_in_and_returns_only_option_fields():
    app = create_app()
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    category_id = UUID("d216d463-ffff-486f-ae39-9fd066021803")
    connection.execute.return_value.mappings.return_value = [
        {"id": category_id, "name": "Networking", "team_id": UUID(int=1)}
    ]
    app.state.database = engine

    async def check():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/categories")
            assert response.status_code == 401
            connection.execute.assert_not_called()

            app.dependency_overrides[require_account] = lambda: Account(UUID(int=2), "requester")
            response = await client.get("/api/v1/categories")
            assert response.status_code == 200
            assert response.json() == [{"id": str(category_id), "name": "Networking"}]

    asyncio.run(check())
