from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine


# Reset only HelpDesk's custom session settings. PostgreSQL's transaction-local
# settings already expire at commit/rollback, but an accidental session-level
# SET must not survive a pooled connection's next checkout.
_SESSION_SETTINGS = (
    "app.user_id", "app.role", "app.people_filter_scan", "app.deadline_scan",
    "app.escalation_scan", "app.comment_parent", "app.assignment_parent",
    "app.archive_parent", "app.archive_list",
)


def build_engine(database_url: str) -> Engine:
    engine = create_engine(
        database_url,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
        pool_pre_ping=True,
        pool_timeout=3,
    )

    @event.listens_for(engine.pool, "checkout")
    def clear_request_context(dbapi_connection, _record, _proxy) -> None:
        # Pool reset rolls back an unfinished transaction. This explicit reset
        # also clears session-level settings, which a rollback alone preserves.
        dbapi_connection.rollback()
        try:
            with dbapi_connection.cursor() as cursor:
                for setting in _SESSION_SETTINGS:
                    cursor.execute(f"RESET {setting}")
            dbapi_connection.commit()
        except Exception:
            dbapi_connection.rollback()
            raise

    return engine


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
