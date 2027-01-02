"""Exercise real pooled RLS isolation against the disposable seeded CI database."""

import os
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.database import build_engine
from app.identity import Account
from app.tickets import set_ticket_identity


TICKETS = {
    "maya": {"50000000-0000-4000-8000-000000000001", "50000000-0000-4000-8000-000000000003"},
    "leo": {"50000000-0000-4000-8000-000000000002", "50000000-0000-4000-8000-000000000004"},
    "jo": {"50000000-0000-4000-8000-000000000003", "50000000-0000-4000-8000-000000000004"},
    "ari": {f"50000000-0000-4000-8000-{number:012d}" for number in range(1, 5)},
}
ACCOUNTS = {
    "maya": Account(UUID("10000000-0000-4000-8000-000000000001"), "requester"),
    "leo": Account(UUID("10000000-0000-4000-8000-000000000002"), "requester"),
    "jo": Account(UUID("10000000-0000-4000-8000-000000000003"), "agent"),
    "ari": Account(UUID("10000000-0000-4000-8000-000000000004"), "admin"),
}


def visible_tickets(connection) -> set[str]:
    return set(connection.execute(text("SELECT id::text FROM public.tickets ORDER BY id")).scalars())


def no_identity(connection) -> None:
    row = connection.execute(text("""
        SELECT pg_backend_pid(), current_user, row_security_active('public.tickets'),
               NULLIF(current_setting('app.user_id', true), ''),
               NULLIF(current_setting('app.role', true), '')
    """)).one()
    assert row[1] == "helpdesk_app" and row[2], "Run under the restricted RLS role"
    assert row[3] is None and row[4] is None, "Pooled connection retained an identity"
    assert not visible_tickets(connection), "Missing identity exposed tickets"


def main() -> None:
    database_url = os.environ["DATABASE_URL"]
    url = make_url(database_url)
    if url.drivername != "postgresql+psycopg" or url.host not in ("127.0.0.1", "localhost") \
            or url.database != "helpdesk_lite" or url.username != "helpdesk_app":
        raise SystemExit("Use only the disposable seeded helpdesk_lite database as helpdesk_app")
    engine = build_engine(database_url)
    backend_pid = None
    try:
        for name in ("maya", "leo", "jo", "ari", "maya", "leo"):
            with engine.begin() as connection:
                pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
                if backend_pid is not None:
                    assert pid == backend_pid, "Expected to reuse the same pooled backend"
                backend_pid = pid
                no_identity(connection)
                set_ticket_identity(connection, ACCOUNTS[name])
                assert visible_tickets(connection) == TICKETS[name], name
            with engine.connect() as connection:
                no_identity(connection)

        try:
            with engine.begin() as connection:
                set_ticket_identity(connection, ACCOUNTS["ari"])
                assert visible_tickets(connection) == TICKETS["ari"]
                raise RuntimeError("simulate request failure")
        except RuntimeError:
            pass
        with engine.connect() as connection:
            no_identity(connection)

        with engine.begin() as first:
            set_ticket_identity(first, ACCOUNTS["maya"])
            first_pid = first.execute(text("SELECT pg_backend_pid()")).scalar_one()
            with engine.connect() as second:
                assert second.execute(text("SELECT pg_backend_pid()")).scalar_one() != first_pid
                no_identity(second)
            assert visible_tickets(first) == TICKETS["maya"]

        # Simulate a mistaken session-level setting. Rollback on return alone
        # cannot clear it; the checkout guard must clear it before another use.
        with engine.begin() as connection:
            connection.execute(text("SELECT set_config('app.user_id', :id, false), "
                                    "set_config('app.role', 'admin', false), "
                                    "set_config('app.archive_list', 'yes', false)"),
                               {"id": str(ACCOUNTS["ari"].id)})
        with engine.connect() as connection:
            no_identity(connection)
            assert connection.execute(text("SELECT NULLIF(current_setting('app.archive_list', true), '')")).scalar_one_or_none() is None
        print("Pooled identity isolation passed: reuse, concurrent checkout, commit, rollback and session contamination")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
