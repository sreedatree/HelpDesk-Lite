from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def build_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
        pool_pre_ping=True,
        pool_timeout=3,
    )


def check_database(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
