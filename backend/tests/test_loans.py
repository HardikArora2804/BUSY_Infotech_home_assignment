import os
import threading
import time
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.clock import today_local
from app.config import get_settings, normalize_database_url
from app.errors import DomainError
from app.models import Item, Loan, LoanEvent, User, UserRole
from app.services import loans as loans_service
from tests.conftest import BACKEND_DIR, FixedClock, create_test_user

CSRF = {"X-Requested-With": "fetch"}


def _login(client: TestClient, email: str, password: str = "pass1234") -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=CSRF,
    )
    assert resp.status_code == 200


def _create_item(client: TestClient, code: str, title: str, category: str = "Cameras") -> int:
    resp = client.post(
        "/api/items",
        json={"code": code, "title": title, "category": category},
        headers=CSRF,
    )
    assert resp.status_code == 201
    return int(resp.json()["id"])


def test_concurrent_requests_only_one_open_loan_survives(fixed_clock: FixedClock) -> None:
    base_url = make_url(normalize_database_url(get_settings().database_url))
    admin_url = base_url.set(database="postgres")
    conc_db = "asset_lending_conc_test"
    conc_url = base_url.set(database=conc_db)

    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {conc_db} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {conc_db}"))

    prev_db_env = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = conc_url.render_as_string(hide_password=False)
    get_settings.cache_clear()

    conc_engine = create_engine(conc_url, pool_pre_ping=True)
    try:
        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        command.upgrade(alembic_cfg, "head")

        now = fixed_clock.now()
        today = today_local(now, get_settings().tz)

        with Session(bind=conc_engine, autocommit=False, autoflush=False) as setup_db:
            with setup_db.begin():
                m1 = User(
                    email="m1@example.com",
                    name="Member One",
                    password_hash=hash_password("pass1234"),
                    role=UserRole.MEMBER,
                    created_at=now,
                )
                m2 = User(
                    email="m2@example.com",
                    name="Member Two",
                    password_hash=hash_password("pass1234"),
                    role=UserRole.MEMBER,
                    created_at=now,
                )
                item = Item(
                    code="RACE-01",
                    title="Leica Q3",
                    category="Cameras",
                    created_at=now,
                    updated_at=now,
                )
                setup_db.add_all([m1, m2, item])
                setup_db.flush()
                m1_id, m2_id, item_id = m1.id, m2.id, item.id

        session_a = Session(bind=conc_engine, autocommit=False, autoflush=False)
        session_b = Session(bind=conc_engine, autocommit=False, autoflush=False)
        b_errors: list[Exception] = []
        b_started = threading.Event()

        def run_b() -> None:
            try:
                with session_b.begin():
                    actor_b = session_b.get(User, m2_id)
                    assert actor_b is not None
                    b_started.set()
                    loans_service.request_loan(
                        session_b, actor_b, now, today, item_id=item_id
                    )
            except Exception as exc:
                b_errors.append(exc)

        try:
            session_a.begin()
            actor_a = session_a.get(User, m1_id)
            assert actor_a is not None
            loans_service.request_loan(session_a, actor_a, now, today, item_id=item_id)

            thread_b = threading.Thread(target=run_b)
            thread_b.start()
            assert b_started.wait(timeout=5)
            time.sleep(0.3)

            session_a.commit()
            thread_b.join(timeout=5)
            assert not thread_b.is_alive()

            assert len(b_errors) == 1
            assert isinstance(b_errors[0], DomainError)
            assert b_errors[0].http_status == 409
            assert b_errors[0].code == "ITEM_UNAVAILABLE"

            with Session(bind=conc_engine) as verify_db:
                loan_count = verify_db.scalar(select(func.count()).select_from(Loan))
                assert loan_count == 1
        finally:
            session_a.close()
            session_b.close()
    finally:
        conc_engine.dispose()
        if prev_db_env is not None:
            os.environ["DATABASE_URL"] = prev_db_env
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()
        with admin_engine.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {conc_db} WITH (FORCE)"))
        admin_engine.dispose()


def test_direct_issue_on_requested_item_returns_409_with_rule_message(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    m1 = create_test_user(
        db_session,
        email="sneha@example.com",
        name="Sneha Pillai",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )
    m2 = create_test_user(
        db_session,
        email="rohit@example.com",
        name="Rohit Chawla",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "CAM-07", "Fujifilm X-T5")

    _login(client, m1.email)
    req = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF)
    assert req.status_code == 201

    _login(client, "lib@example.com")
    due = (today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=5)).isoformat()
    direct = client.post(
        "/api/loans",
        json={"item_id": item_id, "borrower_id": m2.id, "due_date": due},
        headers=CSRF,
    )
    assert direct.status_code == 409
    assert direct.json()["code"] == "ITEM_UNAVAILABLE"
    assert "Sneha Pillai" in direct.json()["message"]


def test_loan_events_are_append_only_in_postgres(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "AUD-01", "Zoom H6")

    _login(client, member.email)
    loan_id = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).json()["id"]

    with pytest.raises(DBAPIError, match="append-only"):
        with db_session.begin_nested():
            db_session.execute(
                text("UPDATE loan_events SET note = 'tampered' WHERE loan_id = :id"),
                {"id": loan_id},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        with db_session.begin_nested():
            db_session.execute(
                text("DELETE FROM loan_events WHERE loan_id = :id"),
                {"id": loan_id},
            )

    with pytest.raises(DBAPIError, match="append-only"):
        with db_session.begin_nested():
            db_session.execute(text("TRUNCATE TABLE loan_events"))

    count = db_session.scalar(
        select(func.count()).select_from(LoanEvent).where(LoanEvent.loan_id == loan_id)
    )
    assert count == 1


def test_lost_marks_item_missing_and_found_reopens_item(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "DRONE-09", "Mavic 3")
    due = (today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=7)).isoformat()
    loan_id = client.post(
        "/api/loans",
        json={"item_id": item_id, "borrower_id": member.id, "due_date": due},
        headers=CSRF,
    ).json()["id"]

    lost_resp = client.post(
        f"/api/loans/{loan_id}/lost",
        json={"note": "Left on studio rack"},
        headers=CSRF,
    )
    assert lost_resp.status_code == 200
    assert lost_resp.json()["status"] == "lost"

    item_missing = client.get(f"/api/items/{item_id}").json()
    assert item_missing["availability"] == "missing"
    assert item_missing["missing_since"] is not None

    _login(client, member.email)
    refused = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF)
    assert refused.status_code == 409
    assert refused.json()["code"] == "ITEM_MISSING"

    _login(client, "lib@example.com")
    found_resp = client.post(
        f"/api/items/{item_id}/found",
        json={"note": "Returned to cabinet B"},
        headers=CSRF,
    )
    assert found_resp.status_code == 200
    assert found_resp.json()["availability"] == "available"
    assert found_resp.json()["missing_since"] is None

    lost_loan = client.get(f"/api/loans/{loan_id}").json()
    assert lost_loan["status"] == "lost"
    assert [e["type"] for e in lost_loan["events"]] == ["requested", "issued", "lost", "found"]

    _login(client, member.email)
    new_req = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF)
    assert new_req.status_code == 201


def test_cannot_archive_item_with_open_loan(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "TRIP-11", "Carbon Tripod")

    _login(client, member.email)
    loan_id = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).json()["id"]

    _login(client, "lib@example.com")
    assert client.post(f"/api/items/{item_id}/archive", headers=CSRF).status_code == 409

    due = (today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=3)).isoformat()
    client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": due},
        headers=CSRF,
    )
    assert client.post(f"/api/items/{item_id}/archive", headers=CSRF).status_code == 409

    client.post(f"/api/loans/{loan_id}/return", json={}, headers=CSRF)
    archived = client.post(f"/api/items/{item_id}/archive", headers=CSRF)
    assert archived.status_code == 200

    _login(client, member.email)
    assert client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).status_code == 404


def test_loan_authorization_and_member_privacy(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    m1 = create_test_user(
        db_session,
        email="sneha@example.com",
        name="Sneha SecretName",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )
    m2 = create_test_user(
        db_session,
        email="rohit@example.com",
        name="Rohit Chawla",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "LENS-24", "24-70mm f/2.8")

    # Member A passes borrower_id=m2.id; server must ignore it and use m1.id
    _login(client, m1.email)
    loan_resp = client.post(
        "/api/loans",
        json={"item_id": item_id, "borrower_id": m2.id},
        headers=CSRF,
    )
    assert loan_resp.status_code == 201
    loan_id = loan_resp.json()["id"]
    assert loan_resp.json()["borrower"]["id"] == m1.id

    # Member A cannot issue, return, mark lost, mark found, or add notes
    due = (today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=3)).isoformat()
    assert client.post(
        f"/api/loans/{loan_id}/issue", json={"due_date": due}, headers=CSRF
    ).status_code == 403
    assert client.post(f"/api/loans/{loan_id}/return", json={}, headers=CSRF).status_code == 403
    assert client.post(f"/api/loans/{loan_id}/lost", json={}, headers=CSRF).status_code == 403
    assert client.post(
        f"/api/loans/{loan_id}/notes", json={"text": "hi"}, headers=CSRF
    ).status_code == 403
    assert client.post(f"/api/items/{item_id}/found", json={}, headers=CSRF).status_code == 403

    # Member B gets 404 on Member A's loan, 404 on cancel, and sees no loans on item detail
    _login(client, m2.email)
    assert client.get(f"/api/loans/{loan_id}").status_code == 404
    assert client.post(f"/api/loans/{loan_id}/cancel", json={}, headers=CSRF).status_code == 404
    item_for_b = client.get(f"/api/items/{item_id}").json()
    assert item_for_b["availability"] == "requested"
    assert item_for_b["loans"] == []

    # Conflict message to Member B never reveals Member A's name
    conflict_b = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF)
    assert conflict_b.status_code == 409
    assert "Sneha" not in conflict_b.json()["message"]

    # Librarian sees all loans on item detail
    _login(client, "lib@example.com")
    item_for_lib = client.get(f"/api/items/{item_id}").json()
    assert len(item_for_lib["loans"]) == 1
    assert item_for_lib["loans"][0]["borrower"]["id"] == m1.id


def test_full_lifecycle_overdue_availability_and_notes(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "CAM-88", "Sony FX3")

    # Member requests then cancels own request
    _login(client, member.email)
    cancelled_id = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).json()["id"]
    cancelled = client.post(f"/api/loans/{cancelled_id}/cancel", json={}, headers=CSRF)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Re-request after cancel
    loan_id = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).json()["id"]

    # Librarian issues with due_date = today + 2 days
    _login(client, "lib@example.com")
    due = today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=2)
    issued = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": due.isoformat(), "note": "Checked battery"},
        headers=CSRF,
    )
    assert issued.status_code == 200
    assert issued.json()["effective_status"] == "issued"
    assert client.get(f"/api/items/{item_id}").json()["availability"] == "out"

    # Advance clock past due_date
    fixed_clock.set(fixed_clock.now() + timedelta(days=3))
    overdue_loan = client.get(f"/api/loans/{loan_id}").json()
    assert overdue_loan["status"] == "issued"
    assert overdue_loan["effective_status"] == "overdue"
    assert client.get(f"/api/items/{item_id}").json()["availability"] == "overdue"

    # Standalone librarian note + return
    noted = client.post(
        f"/api/loans/{loan_id}/notes",
        json={"text": "Sent reminder"},
        headers=CSRF,
    )
    assert noted.status_code == 200

    returned = client.post(
        f"/api/loans/{loan_id}/return",
        json={"note": "Returned intact"},
        headers=CSRF,
    )
    assert returned.status_code == 200
    assert returned.json()["status"] == "returned"
    assert [e["type"] for e in returned.json()["events"]] == [
        "requested",
        "issued",
        "note",
        "returned",
    ]
    assert client.get(f"/api/items/{item_id}").json()["availability"] == "available"


def test_issue_refuses_archived_item_and_validation_returns_domain_json(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = _create_item(client, "ARC-ISSUE-1", "Lens Pre-Archive")

    _login(client, member.email)
    loan_id = client.post("/api/loans", json={"item_id": item_id}, headers=CSRF).json()["id"]

    # Simulate item marked archived/missing directly on DB row before issue executes
    tx = db_session.begin_nested() if db_session.in_transaction() else db_session.begin()
    with tx:
        item = db_session.get(Item, item_id)
        assert item is not None
        item.archived_at = fixed_clock.now()
        db_session.flush()

    _login(client, "lib@example.com")
    due = today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=2)
    refused = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": due.isoformat()},
        headers=CSRF,
    )
    assert refused.status_code == 409
    assert refused.json()["code"] == "ITEM_ARCHIVED"

    # Malformed 422 payload uses DomainError shape {code, message}
    bad_req = client.post(
        f"/api/loans/{loan_id}/issue",
        json={"due_date": "not-a-date"},
        headers=CSRF,
    )
    assert bad_req.status_code == 422
    assert bad_req.json()["code"] == "VALIDATION_ERROR"
    assert "due_date" in bad_req.json()["message"]


def test_all_db_dependencies_use_function_scope() -> None:
    from fastapi.routing import APIRoute

    from app.db import get_db
    from app.main import app

    api_routes: list[APIRoute] = []
    route_stack = list(app.routes)
    while route_stack:
        route = route_stack.pop()
        if isinstance(route, APIRoute):
            api_routes.append(route)
        original_router = getattr(route, "original_router", None)
        if original_router is not None:
            route_stack.extend(original_router.routes)

    checked = 0
    for route in api_routes:
        stack = list(route.dependant.dependencies)
        while stack:
            dep = stack.pop()
            if dep.call is get_db:
                checked += 1
                assert dep.scope == "function", f"{route.path} get_db must use scope='function'"
            stack.extend(dep.dependencies)
    assert checked > 0
