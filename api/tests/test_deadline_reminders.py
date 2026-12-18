import asyncio
import sqlite3
from unittest.mock import MagicMock
from uuid import UUID

import httpx

from app.deadline_reminders import ELIGIBLE_DEADLINE, check_deadline_reminders
from app.identity import Account, require_account
from app.main import create_app


def test_only_working_tickets_in_remaining_quarter_qualify():
    with sqlite3.connect(":memory:") as database:
        database.create_function("statement_timestamp", 0, lambda: 3)
        database.execute("CREATE TABLE tickets (status text, deleted_at int, sla_started_at real, due_at real)")
        database.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?)", [
            ("open", None, 0, 4),
            ("in_progress", None, 0, 4),
            ("closed", None, 0, 4),
            ("open", None, 0, 3),
            ("open", None, 0, 5),
            ("open", None, None, None),
            ("open", 1, 0, 4),
        ])
        result = database.execute(f"SELECT {ELIGIBLE_DEADLINE} FROM tickets AS ticket ORDER BY rowid")
        assert [bool(row[0]) for row in result] == [True, True, False, False, False, False, False]


def test_scan_locks_eligible_tickets_and_deduplicates_by_cycle():
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.side_effect = [1, 0]
    connection.execute.return_value.mappings.return_value = []
    account = Account(UUID(int=1), "agent")

    assert check_deadline_reminders(engine, account).created_count == 1
    assert check_deadline_reminders(engine, account).created_count == 0

    scans = connection.execute.call_args_list[1::3]
    assert len(scans) == 2
    for scan in scans:
        sql = str(scan.args[0])
        assert "ticket.assignee_id = :recipient" in sql
        assert "FOR NO KEY UPDATE OF ticket SKIP LOCKED" in sql
        assert "ON CONFLICT (ticket_id, cycle_no) DO NOTHING" in sql
        assert scan.args[1] == {"recipient": account.id}


def test_requester_cannot_list_or_generate_reminders():
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=2), "requester")

    async def check():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            assert (await client.get("/api/v1/deadline-reminders")).status_code == 403
            assert (await client.post("/api/v1/deadline-reminders/check")).status_code == 403

    asyncio.run(check())
