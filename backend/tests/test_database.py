import os
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import OperationalError

from app.core.database import Base


def create_test_engine(
    tmp_path: Path,
    sqlite_filename: str,
    *,
    connect_args: dict | None = None,
) -> Engine:
    postgres_url = os.getenv("TEST_POSTGRES_URL")
    if postgres_url:
        engine = create_engine(postgres_url, pool_pre_ping=True)
        reset_postgres_data(engine)
        return engine

    engine = create_engine(
        f"sqlite:///{tmp_path / sqlite_filename}",
        connect_args=connect_args or {"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine


def reset_postgres_data(engine: Engine) -> None:
    if engine.dialect.name != "postgresql":
        return
    table_names = [table.name for table in Base.metadata.sorted_tables]
    preparer = engine.dialect.identifier_preparer
    quoted_names = ", ".join(preparer.quote(name) for name in table_names)
    try:
        with engine.begin() as connection:
            connection.execute(text(f"TRUNCATE TABLE {quoted_names} RESTART IDENTITY CASCADE"))
    except OperationalError as exc:
        engine.dispose()
        raise RuntimeError(
            "PostgreSQL integration tests require a freshly migrated disposable database; "
            "run `alembic upgrade head` before pytest."
        ) from exc
