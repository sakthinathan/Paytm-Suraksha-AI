from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
_connect_args = (
    {"check_same_thread": False} if settings.sqlalchemy_database_url.startswith("sqlite") else {}
)
_engine_options = {"connect_args": _connect_args, "pool_pre_ping": True}
if settings.sqlalchemy_database_url.startswith("postgresql+"):
    _engine_options.update(
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
    )
    _connect_args["connect_timeout"] = settings.database_connect_timeout_seconds
engine = create_engine(settings.sqlalchemy_database_url, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
