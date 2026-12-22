from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.identity import Account
from app.tickets import ResolveRequest, close_assigned_ticket

AGENT = Account(UUID(int=1), "agent")
TICKET = UUID(int=2)


def test_blank_resolution_is_rejected():
    with pytest.raises(ValidationError):
        ResolveRequest(version=1, resolution="   ")


@pytest.mark.parametrize(
    ("visible", "expected"),
    [(None, 404), ({"assignee_id": UUID(int=3)}, 403), ({"assignee_id": AGENT.id}, 409)],
)
def test_failed_resolution_does_not_write_history(visible, expected):
    engine = MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.one_or_none.side_effect = [None, visible]

    with pytest.raises(HTTPException) as failure:
        close_assigned_ticket(engine, AGENT, TICKET, ResolveRequest(version=1, resolution="Fixed the printer."))

    assert failure.value.status_code == expected
    assert connection.execute.call_count == 3
