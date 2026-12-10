import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.auth.rate_limit import login_rate_limiter
from app.clock import get_clock
from app.config import get_settings, normalize_database_url
from app.db import get_db
from app.main import app
from app.models import User, UserRole

BACKEND_DIR = Path(__file__).resolve().parents[1]
_LOCAL_DB_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "postgres", "db"})


class FixedClock:
    def __init__(self, initial: datetime) -> None:
        self.current = initial

    def now(self) -> datetime:
        return self.current

    def set(self, value: datetime) -> None:
        self.current = value


def _test_database_url() -> str:
    override = os.environ.get("TEST_DATABASE_URL")
    if override:
        return normalize_database_url(override)
    return get_settings().database_url


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    url = _test_database_url()
    parsed_host = make_url(url).host
    if parsed_host not in _LOCAL_DB_HOSTS:
        raise RuntimeError(
            f"Refusing to run destructive test fixture against non-local host {parsed_host!r}. "
            "Unset DATABASE_URL / TEST_DATABASE_URL or point it at local Docker Postgres."
        )
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()

    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    login_rate_limiter.clear_all()
    conn = db_engine.connect()
    outer_tx = conn.begin()
    session = Session(
        bind=conn,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        login_rate_limiter.clear_all()
        session.close()
        outer_tx.rollback()
        conn.close()


def create_test_user(
    db: Session,
    *,
    email: str,
    name: str,
    role: UserRole,
    now: datetime,
    password: str = "pass1234",
) -> User:
    tx = db.begin_nested() if db.in_transaction() else db.begin()
    with tx:
        user = User(
            email=email,
            name=name,
            password_hash=hash_password(password),
            role=role,
            created_at=now,
        )
        db.add(user)
        db.flush()
        return user


@pytest.fixture
def fixed_clock() -> FixedClock:
    return FixedClock(datetime(2026, 6, 15, 10, 0, tzinfo=UTC))


@pytest.fixture
def client(db_session: Session, fixed_clock: FixedClock) -> Iterator[TestClient]:
    def override_db() -> Iterator[Session]:
        if db_session.in_transaction():
            with db_session.begin_nested():
                yield db_session
        else:
            with db_session.begin():
                yield db_session

    def override_clock() -> FixedClock:
        return fixed_clock

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_clock] = override_clock
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
