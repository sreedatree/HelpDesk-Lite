import sqlite3
from unittest.mock import MagicMock
from uuid import UUID

from app.identity import Account
from app.tickets import OVERDUE_CONDITION, read_ticket_page


def test_overdue_boundary_and_ticket_state():
    # Use a fixed transaction time to exercise the shared SQL predicate.
    with sqlite3.connect(":memory:") as database:
        database.create_function("transaction_timestamp", 0, lambda: "2026-12-18T17:00:00")
        database.execute("CREATE TABLE tickets (status text, deleted_at text, due_at text)")
        database.executemany("INSERT INTO tickets VALUES (?, ?, ?)", [
            ("open", None, "2026-12-18T17:00:00"),
            ("in_progress", None, "2026-12-18T16:59:59"),
            ("open", None, "2026-12-18T17:00:01"),
            ("open", None, None),
            ("closed", None, "2026-12-18T16:00:00"),
            ("open", "2026-12-18T16:15:00", "2026-12-18T16:00:00"),
        ])
        results = database.execute(f"SELECT {OVERDUE_CONDITION} FROM tickets ORDER BY rowid").fetchall()

    assert results == [(1,), (1,), (0,), (0,), (0,), (0,)]


def test_overdue_filter_is_applied_to_total_and_page():
    engine = MagicMock()
    connection = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = 27
    connection.execute.return_value.mappings.return_value = []

    page = read_ticket_page(engine, Account(UUID(int=1), "agent"), "open", 2, 25, overdue_only=True)

    count, items = connection.execute.call_args_list[-2:]
    predicate = f"WHERE status = :status AND {OVERDUE_CONDITION}"
    assert predicate in str(count.args[0])
    assert predicate in str(items.args[0])
    assert items.args[1] == {"status": "open", "page_size": 25, "offset": 25}
    assert page.total == 27
