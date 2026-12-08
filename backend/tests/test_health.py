from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.clock import today_local
from app.config import normalize_database_url


def test_healthz_returns_ok(client: TestClient) -> None:
    response = client.get("/api/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_normalize_database_url() -> None:
    assert (
        normalize_database_url("postgres://user:pw@host:5432/db")
        == "postgresql+psycopg://user:pw@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pw@host:5432/db")
        == "postgresql+psycopg://user:pw@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pw@host:5432/db")
        == "postgresql+psycopg://user:pw@host:5432/db"
    )


def test_today_local_respects_timezone() -> None:
    utc_instant = datetime(2026, 6, 15, 20, 0, tzinfo=UTC)
    assert today_local(utc_instant, ZoneInfo("UTC")) == date(2026, 6, 15)
    assert today_local(utc_instant, ZoneInfo("Asia/Kolkata")) == date(2026, 6, 16)
