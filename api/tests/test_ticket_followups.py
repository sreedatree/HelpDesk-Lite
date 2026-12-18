from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.identity import Account
from app.tickets import TicketCreate, create_ticket, require_followup_original

LEO = Account(UUID(int=1), "requester")
ORIGINAL = UUID(int=2)


@pytest.mark.parametrize(
    ("locked", "eligible", "expected"),
    [(None, None, 404), (None, (False,), 409), (ORIGINAL, (False,), 409)],
)
def test_followup_requires_visible_expired_original(locked, eligible, expected):
    connection = MagicMock()
    connection.execute.return_value.scalar_one_or_none.return_value = locked
    connection.execute.return_value.one_or_none.return_value = eligible

    with pytest.raises(HTTPException) as failure:
        require_followup_original(connection, LEO, ORIGINAL)

    assert failure.value.status_code == expected
    assert "FOR UPDATE" in str(connection.execute.call_args_list[0].args[0])


def test_followup_checks_inclusive_deadline_after_locking():
    connection = MagicMock()
    connection.execute.return_value.scalar_one_or_none.return_value = ORIGINAL
    connection.execute.return_value.one_or_none.return_value = (True,)

    require_followup_original(connection, LEO, ORIGINAL)

    deadline_query = connection.execute.call_args_list[1]
    assert "closed_at + interval '168 hours' <= statement_timestamp()" in str(deadline_query.args[0])
    assert deadline_query.args[1] == {"original_id": ORIGINAL, "requester": LEO.id}


def test_followup_retry_cannot_reuse_key_from_unlinked_ticket(monkeypatch):
    new_ticket = TicketCreate(
        request_id=UUID(int=3), title="Wi-Fi drops again", description="In the lab.",
        category_id=UUID(int=4), impact="workaround",
    )
    monkeypatch.setattr("app.tickets.require_followup_original", MagicMock())
    monkeypatch.setattr("app.tickets.find_submission", lambda *_: {
        "original_submission": new_ticket.model_dump(mode="json", exclude={"request_id"}),
        "follow_up_of_id": None,
    })

    with pytest.raises(HTTPException) as failure:
        create_ticket(MagicMock(), LEO, new_ticket, original_id=ORIGINAL)

    assert failure.value.status_code == 409
