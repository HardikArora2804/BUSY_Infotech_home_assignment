from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import today_local
from app.config import get_settings
from app.models import UserRole
from tests.conftest import FixedClock, create_test_user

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


def test_overdue_alert_dismiss_and_reappears_on_new_loan(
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
    item_id = _create_item(client, "ALR-1", "Projector A")

    # 1. Issue loan #1 due today (not overdue yet)
    day0_today = today_local(fixed_clock.now(), get_settings().tz)
    loan1_id = client.post(
        "/api/loans",
        json={
            "item_id": item_id,
            "borrower_id": member.id,
            "due_date": day0_today.isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    assert client.get("/api/alerts/count").json()["count"] == 0
    assert client.post(f"/api/alerts/{loan1_id}/dismiss", headers=CSRF).status_code == 409

    # 2. Advance past due -> alert appears
    fixed_clock.set(fixed_clock.now() + timedelta(days=1))
    alerts_resp = client.get("/api/alerts").json()
    assert alerts_resp["count"] == 1
    assert alerts_resp["alerts"][0]["loan_id"] == loan1_id
    assert alerts_resp["alerts"][0]["days_overdue"] == 1
    assert client.get("/api/alerts/count").json()["count"] == 1

    # 3. Dismiss -> disappears; double-dismiss is idempotent (not 500)
    dismiss1 = client.post(f"/api/alerts/{loan1_id}/dismiss", headers=CSRF)
    assert dismiss1.status_code == 200
    assert dismiss1.json()["dismissed"] is True
    dismiss2 = client.post(f"/api/alerts/{loan1_id}/dismiss", headers=CSRF)
    assert dismiss2.status_code == 200
    assert client.get("/api/alerts/count").json()["count"] == 0
    assert client.get("/api/alerts").json()["alerts"] == []

    # 4. Return loan #1 and issue a NEW loan #2 on the same item
    assert client.post(f"/api/loans/{loan1_id}/return", headers=CSRF).status_code == 200
    day1_today = today_local(fixed_clock.now(), get_settings().tz)
    loan2_id = client.post(
        "/api/loans",
        json={
            "item_id": item_id,
            "borrower_id": member.id,
            "due_date": day1_today.isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    assert loan2_id != loan1_id
    assert client.get("/api/alerts/count").json()["count"] == 0

    # 5. Advance past loan #2 due date -> alert returns for loan #2!
    fixed_clock.set(fixed_clock.now() + timedelta(days=2))
    re_alerts = client.get("/api/alerts").json()
    assert re_alerts["count"] == 1
    assert re_alerts["alerts"][0]["loan_id"] == loan2_id
    assert re_alerts["alerts"][0]["days_overdue"] == 2
    assert client.get("/api/alerts/count").json()["count"] == 1


def test_alerts_permissions_csrf_and_validation(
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
    assert client.post("/api/alerts/999999/dismiss", headers=CSRF).status_code == 404
    assert client.post("/api/alerts/999999/dismiss").status_code == 403

    _login(client, member.email)
    assert client.get("/api/alerts").status_code == 403
    assert client.get("/api/alerts/count").status_code == 403
    assert client.post("/api/alerts/1/dismiss", headers=CSRF).status_code == 403
