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


def test_loan_list_filters_issued_includes_overdue(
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
    item_req = _create_item(client, "REQ-1", "Tripod Requested")
    item_out = _create_item(client, "OUT-1", "Lens On Time")
    item_due = _create_item(client, "DUE-1", "Mic Overdue")
    item_ret = _create_item(client, "RET-1", "Monitor Returned")
    item_lost = _create_item(client, "LOST-1", "Battery Lost")
    item_can = _create_item(client, "CAN-1", "Cable Cancelled")

    today = today_local(fixed_clock.now(), get_settings().tz)

    # Requested + Cancelled
    _login(client, m1.email)
    assert client.post("/api/loans", json={"item_id": item_req}, headers=CSRF).status_code == 201
    can_id = client.post("/api/loans", json={"item_id": item_can}, headers=CSRF).json()["id"]
    assert client.post(f"/api/loans/{can_id}/cancel", headers=CSRF).status_code == 200

    # Issued on-time, Returned, Lost, and Overdue
    _login(client, "lib@example.com")
    assert (
        client.post(
            "/api/loans",
            json={
                "item_id": item_out,
                "borrower_id": m1.id,
                "due_date": (today + timedelta(days=3)).isoformat(),
            },
            headers=CSRF,
        ).status_code
        == 201
    )

    ret_id = client.post(
        "/api/loans",
        json={
            "item_id": item_ret,
            "borrower_id": m2.id,
            "due_date": (today + timedelta(days=2)).isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{ret_id}/return", headers=CSRF).status_code == 200

    lost_id = client.post(
        "/api/loans",
        json={
            "item_id": item_lost,
            "borrower_id": m2.id,
            "due_date": (today + timedelta(days=2)).isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{lost_id}/lost", headers=CSRF).status_code == 200

    # Issue item_due due today, then advance clock past due
    assert (
        client.post(
            "/api/loans",
            json={
                "item_id": item_due,
                "borrower_id": m2.id,
                "due_date": today.isoformat(),
            },
            headers=CSRF,
        ).status_code
        == 201
    )
    fixed_clock.set(fixed_clock.now() + timedelta(days=1))

    all_resp = client.get("/api/loans")
    assert all_resp.status_code == 200
    assert all_resp.json()["total"] == 6

    issued = client.get("/api/loans", params={"status": "issued"}).json()
    overdue = client.get("/api/loans", params={"status": "overdue"}).json()
    assert overdue["total"] == 1
    assert overdue["rows"][0]["effective_status"] == "overdue"
    # "issued" filter includes overdue + non-overdue issued
    assert issued["total"] == 2
    assert {r["effective_status"] for r in issued["rows"]} == {"issued", "overdue"}

    for status_name in ("requested", "returned", "lost", "cancelled"):
        res = client.get("/api/loans", params={"status": status_name}).json()
        assert res["total"] == 1
        assert res["rows"][0]["effective_status"] == status_name


def test_loan_list_sorting_nulls_last_and_stable_pagination(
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
    items = [_create_item(client, f"IT-{i}", f"Item {i}") for i in range(5)]
    today = today_local(fixed_clock.now(), get_settings().tz)

    # Two tied due dates, an earlier due date, an overdue loan, and a null-due request
    same_due = (today + timedelta(days=5)).isoformat()
    earlier_due = (today + timedelta(days=2)).isoformat()

    _login(client, member.email)
    req_id = client.post("/api/loans", json={"item_id": items[0]}, headers=CSRF).json()["id"]

    _login(client, "lib@example.com")
    l1 = client.post(
        "/api/loans",
        json={"item_id": items[1], "borrower_id": member.id, "due_date": same_due},
        headers=CSRF,
    ).json()["id"]
    l2 = client.post(
        "/api/loans",
        json={"item_id": items[2], "borrower_id": member.id, "due_date": same_due},
        headers=CSRF,
    ).json()["id"]
    l3 = client.post(
        "/api/loans",
        json={"item_id": items[3], "borrower_id": member.id, "due_date": earlier_due},
        headers=CSRF,
    ).json()["id"]
    l4 = client.post(
        "/api/loans",
        json={"item_id": items[4], "borrower_id": member.id, "due_date": today.isoformat()},
        headers=CSRF,
    ).json()["id"]
    fixed_clock.set(fixed_clock.now() + timedelta(days=1))

    # due_date asc: overdue (l4), earlier (l3), tied (l1, l2), NULL last (req_id)
    asc_resp = client.get("/api/loans", params={"sort": "due_date", "dir": "asc"}).json()
    asc_ids = [r["id"] for r in asc_resp["rows"]]
    assert asc_ids == [l4, l3, l1, l2, req_id]

    # due_date desc: NULL must stay LAST!
    desc_ids = [
        r["id"]
        for r in client.get("/api/loans", params={"sort": "due_date", "dir": "desc"}).json()["rows"]
    ]
    assert desc_ids[-1] == req_id
    assert desc_ids[:2] == [l1, l2]

    # status asc: overdue (l4) -> issued (l1, l2, l3) -> requested (req_id)
    status_asc = [
        r["id"]
        for r in client.get("/api/loans", params={"sort": "status", "dir": "asc"}).json()["rows"]
    ]
    assert status_asc[0] == l4
    assert status_asc[-1] == req_id

    # Pagination over tied keys (requested_at is identical for l1..l4): no skips or duplicates
    seen: list[int] = []
    for p in (1, 2, 3):
        page_rows = client.get(
            "/api/loans",
            params={"sort": "requested_at", "dir": "desc", "page": p, "page_size": 2},
        ).json()["rows"]
        seen.extend(r["id"] for r in page_rows)
    assert len(seen) == 5
    assert len(set(seen)) == 5

    # Non-allowlisted sort rejected
    bad = client.get("/api/loans", params={"sort": "borrower_name"})
    assert bad.status_code == 422


def test_loan_list_search_escaping_and_member_scoping(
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
        email="alpha@example.com",
        name="Alpha User",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )
    m2 = create_test_user(
        db_session,
        email="beta@example.com",
        name="Beta User",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_pct = _create_item(client, "PCT-1", "100% Cotton Backdrop")
    item_plain = _create_item(client, "PCT-2", "1000W LED Panel")
    item_under = _create_item(client, "UND-1", "Lens_Kit Alpha")

    today = today_local(fixed_clock.now(), get_settings().tz)
    due = (today + timedelta(days=4)).isoformat()

    for it, br in ((item_pct, m1.id), (item_plain, m1.id), (item_under, m2.id)):
        assert (
            client.post(
                "/api/loans",
                json={"item_id": it, "borrower_id": br, "due_date": due},
                headers=CSRF,
            ).status_code
            == 201
        )

    # Literal '%' escape: matches "100% Cotton Backdrop", not "1000W LED Panel"
    pct_res = client.get("/api/loans", params={"q": "100%"}).json()
    assert pct_res["total"] == 1
    assert pct_res["rows"][0]["item"]["code"] == "PCT-1"

    # Literal '_' escape: matches "Lens_Kit", matches single loan only
    und_res = client.get("/api/loans", params={"q": "Lens_Kit"}).json()
    assert und_res["total"] == 1
    assert und_res["rows"][0]["item"]["code"] == "UND-1"

    # Search by borrower email / name
    email_res = client.get("/api/loans", params={"q": "beta@example"}).json()
    assert email_res["total"] == 1
    assert email_res["rows"][0]["borrower"]["id"] == m2.id

    # Filter by borrower_id works for librarian
    lib_m2 = client.get("/api/loans", params={"borrower_id": m2.id}).json()
    assert lib_m2["total"] == 1
    assert lib_m2["rows"][0]["borrower"]["id"] == m2.id

    # Member scoping ignores another user's borrower_id param
    _login(client, m1.email)
    mem_res = client.get("/api/loans", params={"borrower_id": m2.id}).json()
    assert mem_res["total"] == 2
    assert {r["borrower"]["id"] for r in mem_res["rows"]} == {m1.id}
