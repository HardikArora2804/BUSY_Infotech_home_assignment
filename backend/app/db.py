from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=240,
        pool_size=5,
    )


def get_db() -> Iterator[Session]:
    with (
        Session(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        ) as session,
        session.begin(),
    ):
        yield session
