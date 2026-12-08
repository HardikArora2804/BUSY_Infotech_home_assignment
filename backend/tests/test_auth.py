from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import FixedClock, create_test_user

CSRF = {"X-Requested-With": "fetch"}


def test_login_me_and_logout(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="librarian@example.com",
        name="Priya",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
        password="secret-password",
    )

    resp = client.post(
        "/api/auth/login",
        json={"email": "LIBRARIAN@example.com", "password": "secret-password"},
        headers=CSRF,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "librarian"
    set_cookie = resp.headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie or "samesite=lax" in set_cookie.lower()

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "librarian@example.com"

    logout_resp = client.post("/api/auth/logout", headers=CSRF)
    assert logout_resp.status_code == 200

    after_logout = client.get("/api/auth/me")
    assert after_logout.status_code == 401


def test_login_wrong_password_matches_unknown_email_error(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="asha@example.com",
        name="Asha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
        password="correct-password",
    )

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "wrong-password"},
        headers=CSRF,
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
        headers=CSRF,
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json() == unknown_email.json()


def test_me_without_cookie_returns_401(client: TestClient) -> None:
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == "NOT_AUTHENTICATED"


def test_member_forbidden_on_librarian_endpoint(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="member@example.com",
        name="Member",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )
    create_test_user(
        db_session,
        email="lib@example.com",
        name="Lib",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )

    login_member = client.post(
        "/api/auth/login",
        json={"email": "member@example.com", "password": "pass1234"},
        headers=CSRF,
    )
    assert login_member.status_code == 200
    assert client.get("/api/librarian-check").status_code == 403

    login_lib = client.post(
        "/api/auth/login",
        json={"email": "lib@example.com", "password": "pass1234"},
        headers=CSRF,
    )
    assert login_lib.status_code == 200
    assert client.get("/api/librarian-check").status_code == 200


def test_post_without_csrf_header_returns_403(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": "anyone@example.com", "password": "pass"},
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "CSRF_REQUIRED"


def test_login_rate_limit_blocks_and_resets_with_clock(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="rate@example.com",
        name="Rate User",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
        password="good-password",
    )

    for _ in range(5):
        bad = client.post(
            "/api/auth/login",
            json={"email": "rate@example.com", "password": "wrong"},
            headers=CSRF,
        )
        assert bad.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "rate@example.com", "password": "good-password"},
        headers=CSRF,
    )
    assert blocked.status_code == 429

    fixed_clock.set(fixed_clock.now() + timedelta(minutes=5, seconds=1))
    ok = client.post(
        "/api/auth/login",
        json={"email": "rate@example.com", "password": "good-password"},
        headers=CSRF,
    )
    assert ok.status_code == 200
