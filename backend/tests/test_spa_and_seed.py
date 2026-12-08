from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import get_clock
from app.db import get_db
from app.main import create_app
from app.models import User
from app.seed import DEMO_USERS, seed_v1
from tests.conftest import FixedClock


def test_spa_fallback_serves_index_and_keeps_api_404(
    tmp_path: Path,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    (tmp_path / "index.html").write_text("<html><body>SPA</body></html>", encoding="utf-8")
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    spa_app = create_app(static_dir=tmp_path)
    spa_app.dependency_overrides[get_db] = lambda: db_session
    spa_app.dependency_overrides[get_clock] = lambda: fixed_clock

    with TestClient(spa_app) as spa_client:
        assert spa_client.get("/api/healthz").status_code == 200
        assert spa_client.get("/api/does-not-exist").status_code == 404
        assert spa_client.get("/assets/app.js").status_code == 200

        deep_link = spa_client.get("/items/42")
        assert deep_link.status_code == 200
        assert "SPA" in deep_link.text


def test_seed_v1_is_idempotent(db_session: Session, fixed_clock: FixedClock) -> None:
    with db_session.begin():
        first = seed_v1(db_session, fixed_clock.now())
    with db_session.begin():
        second = seed_v1(db_session, fixed_clock.now())

    assert len(first) == len(DEMO_USERS)
    assert len(second) == len(DEMO_USERS)

    rows = db_session.scalars(select(User)).all()
    emails = {u.email for u in rows}
    for email, _name, _role, _pw in DEMO_USERS:
        assert email in emails
