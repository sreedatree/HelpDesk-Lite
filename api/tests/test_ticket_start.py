from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.identity import Account
from app.tickets import start_assigned_ticket

AGENT = Account(UUID(int=1), "agent")
TICKET = UUID(int=2)


@pytest.mark.parametrize(
    ("visible", "expected"),
    [(None, 404), ({"assignee_id": UUID(int=3)}, 403), ({"assignee_id": AGENT.id}, 409)],
)
def test_failed_start_never_writes_audit_record(visible, expected):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one_or_none.side_effect = [None, visible]

    with pytest.raises(HTTPException) as failure:
        start_assigned_ticket(engine, AGENT, TICKET, 1)

    assert failure.value.status_code == expected
    assert connection.execute.call_count == 3
