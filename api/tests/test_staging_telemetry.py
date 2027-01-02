import asyncio
import logging
import re
from uuid import UUID

import httpx

from app.main import create_app


def test_staging_request_logs_template_and_generated_id_without_private_inputs(caplog):
    application = create_app()
    application.state.deployment = "staging"
    application.state.database = None
    ticket_id = UUID(int=100)

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application),
                                    base_url="http://test") as client:
            return await client.get(
                f"/api/v1/tickets/{ticket_id}/attachments?file_name=private-file.png",
                headers={"Authorization": "Bearer private-token", "X-Request-ID": "untrusted-id"},
            )

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = asyncio.run(request())
    assert response.status_code == 401
    generated_id = response.headers["X-Request-ID"]
    assert UUID(generated_id) and generated_id != "untrusted-id"
    message = caplog.records[-1].getMessage()
    assert re.fullmatch(
        r"request_id=[0-9a-f-]+ method=GET route=/api/v1/tickets/\{ticket_id\}/attachments "
        r"status=401 duration_ms=\d+", message,
    )
    assert generated_id in message
    for private_value in (str(ticket_id), "private-file.png", "private-token", "untrusted-id"):
        assert private_value not in message


def test_unmatched_staging_request_does_not_log_raw_path(caplog):
    application = create_app()
    application.state.deployment = "staging"

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application),
                                    base_url="http://test") as client:
            return await client.get("/private-path?token=private-query")

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = asyncio.run(request())
    assert response.status_code == 404
    message = caplog.records[-1].getMessage()
    assert "route=unmatched status=404" in message
    assert "private-path" not in message and "private-query" not in message


def test_staging_logs_unhandled_failure_as_500(caplog):
    application = create_app()
    application.state.deployment = "staging"

    @application.get("/failing-check")
    def failing_check():
        raise RuntimeError("failed")

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(
                app=application, raise_app_exceptions=False), base_url="http://test") as client:
            return await client.get("/failing-check")

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = asyncio.run(request())
    assert response.status_code == 500
    assert "route=/failing-check status=500" in caplog.records[-1].getMessage()
