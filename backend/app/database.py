import os
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache(maxsize=4)
def _engine_for(url: str) -> Engine:
    parsed = make_url(url)
    connect_args = {}
    if parsed.get_backend_name() == 'sqlite':
        connect_args['check_same_thread'] = False
        if parsed.database and parsed.database != ':memory:':
            os.makedirs(os.path.dirname(os.path.abspath(parsed.database)), exist_ok=True)
    return create_engine(url, connect_args=connect_args, hide_parameters=True)


def get_engine() -> Engine:
    return _engine_for(get_settings().database_url)


def SessionLocal() -> Session:
    return Session(bind=get_engine(), autoflush=False)


def init_db() -> None:
    """Create missing tables, then apply additive migrations. Safe to run repeatedly."""
    from app import models_db  # noqa: F401  (registers the tables)

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    if 'completed_at' not in {c['name'] for c in inspect(engine).get_columns('tasks')}:
        with engine.begin() as connection:
            connection.execute(text('ALTER TABLE tasks ADD COLUMN completed_at DATETIME'))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
