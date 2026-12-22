import asyncio
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import MagicMock
from uuid import UUID
from xml.etree import ElementTree
from zipfile import ZipFile

import httpx

from app.identity import Account, require_account
from app.main import create_app
from app.ticket_workbook import XLSX_MEDIA_TYPE
from app.tickets import MAX_EXPORT_ROWS


NS = {"sheet": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def request_export(app, **params):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.get("/api/v1/tickets/export.xlsx", params=params)

    return asyncio.run(request())


def export_app(total, tickets=()):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), "requester")
    app.state.database = MagicMock()
    connection = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = total
    result = connection.execution_options.return_value.execute.return_value.__enter__.return_value
    result.mappings.return_value = iter(tickets)
    return app, connection


def test_export_requires_authentication():
    response = request_export(create_app())
    assert response.status_code == 401


def test_export_writes_all_matching_rows_as_an_xlsx_workbook():
    ticket = {
        "id": UUID(int=2),
        "title": "=1+1",
        "impact": "blocked",
        "status": "open",
        "priority": "high",
        "team_id": UUID(int=3),
        "updated_at": datetime(2026, 12, 20, tzinfo=timezone.utc),
        "due_at": None,
        "is_overdue": True,
    }
    tickets = [ticket] + [{**ticket, "id": UUID(int=index)} for index in range(3, 32)]
    app, connection = export_app(len(tickets), tickets)

    response = request_export(app, q="=1+1", status="open", overdue_only="true", priority="high", team_id=str(UUID(int=3)), category_id=str(UUID(int=4)), requester_id=str(UUID(int=5)), assignee_id=str(UUID(int=6)), page=2, page_size=1)

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_MEDIA_TYPE
    assert response.headers["content-disposition"] == 'attachment; filename="helpdesk-tickets.xlsx"'
    assert response.headers["cache-control"] == "no-store"
    count_sql, count_params = connection.execute.call_args.args
    export_sql, export_params = connection.execution_options.return_value.execute.call_args.args
    assert str(count_sql).partition("WHERE")[2].strip() in str(export_sql)
    assert "ORDER BY updated_at DESC, id DESC" in str(export_sql)
    assert "team_id = :team_id" in str(export_sql)
    assert "category_id = :category_id" in str(export_sql)
    assert "requester_id = :requester_id" in str(export_sql)
    assert "assignee_id = :assignee_id" in str(export_sql)
    assert "LIMIT" not in str(export_sql)
    assert count_params == export_params == {"status": "open", "priority": "high", "team_id": UUID(int=3), "category_id": UUID(int=4), "requester_id": UUID(int=5), "assignee_id": UUID(int=6), "search_text": "=1+1"}

    with ZipFile(BytesIO(response.content)) as workbook:
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
    rows = sheet.findall("sheet:sheetData/sheet:row", NS)
    assert len(rows) == 31
    assert rows[1].find("sheet:c[@r='B2']/sheet:is/sheet:t", NS).text == "=1+1"
    assert rows[-1].find("sheet:c[@r='A31']/sheet:is/sheet:t", NS).text == str(UUID(int=31))
    assert sheet.find(".//sheet:f", NS) is None
    assert sheet.find(".//sheet:hyperlink", NS) is None


def test_export_refuses_more_than_the_row_limit():
    app, connection = export_app(MAX_EXPORT_ROWS + 1)

    response = request_export(app)

    assert response.status_code == 422
    assert "50,000" in response.json()["detail"]
    connection.execution_options.assert_not_called()

def test_export_awaiting_triage_uses_null_predicate_for_count_and_rows():
    app, connection = export_app(0)
    response = request_export(app, priority="awaiting_triage")
    assert response.status_code == 200
    count_sql, count_params = connection.execute.call_args.args
    export_sql, export_params = connection.execution_options.return_value.execute.call_args.args
    assert "priority IS NULL" in str(count_sql)
    assert "priority IS NULL" in str(export_sql)
    assert count_params == export_params == {}


def test_export_rejects_invalid_priority():
    app, connection = export_app(0)
    assert request_export(app, priority="urgent").status_code == 422
    connection.execute.assert_not_called()


def test_export_unassigned_filter_is_shared_by_count_and_rows():
    app, connection = export_app(0)
    response = request_export(app, assignee_id="unassigned", requester_id=str(UUID(int=5)))
    assert response.status_code == 200
    count_sql, count_params = connection.execute.call_args.args
    export_sql, export_params = connection.execution_options.return_value.execute.call_args.args
    assert "assignee_id IS NULL" in str(count_sql)
    assert "assignee_id IS NULL" in str(export_sql)
    assert count_params == export_params == {"requester_id": UUID(int=5)}
