import os

from alembic import context
from sqlalchemy import create_engine, pool


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", transactional_ddl=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    database_url = os.getenv("MIGRATION_DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set MIGRATION_DATABASE_URL to the schema owner's PostgreSQL URL.")

    engine = create_engine(database_url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
