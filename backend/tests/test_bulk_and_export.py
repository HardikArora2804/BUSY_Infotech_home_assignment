import csv
import io
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import today_local
from app.config import get_settings
from app.domain.csv_rows import sanitize_csv_text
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


def test_bulk_return_savepoints_mixed_batch_duplicates_and_limits(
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
    i1 = _create_item(client, "BR-1", "Tripod One")
    i2 = _create_item(client, "BR-2", "Tripod Two")
    i_ret = _create_item(client, "BR-3", "Already Returned")
    i_req = _create_item(client, "BR-4", "Still Requested")

    today = today_local(fixed_clock.now(), get_settings().tz)
    due = (today + timedelta(days=3)).isoformat()

    l_iss1 = client.post(
        "/api/loans",
        json={"item_id": i1, "borrower_id": member.id, "due_date": due},
        headers=CSRF,
    ).json()["id"]
    l_iss2 = client.post(
        "/api/loans",
        json={"item_id": i2, "borrower_id": member.id, "due_date": due},
        headers=CSRF,
    ).json()["id"]
    l_ret = client.post(
        "/api/loans",
        json={"item_id": i_ret, "borrower_id": member.id, "due_date": due},
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{l_ret}/return", headers=CSRF).status_code == 200

    _login(client, member.email)
    l_req = client.post("/api/loans", json={"item_id": i_req}, headers=CSRF).json()["id"]

    # Member cannot call bulk-return
    assert (
        client.post("/api/loans/bulk-return", json={"loan_ids": [l_iss1]}, headers=CSRF).status_code
        == 403
    )

    _login(client, "lib@example.com")
    # Missing CSRF -> 403
    assert client.post("/api/loans/bulk-return", json={"loan_ids": [l_iss1]}).status_code == 403

    # > 200 unique IDs rejected
    too_many = list(range(1, 202))
    assert (
        client.post(
            "/api/loans/bulk-return",
            json={"loan_ids": too_many},
            headers=CSRF,
        ).status_code
        == 422
    )

    # Mixed batch with duplicate ID + unknown ID + invalid states
    unknown_id = 999_999
    batch = client.post(
        "/api/loans/bulk-return",
        json={
            "loan_ids": [l_iss1, l_iss2, l_ret, l_req, unknown_id, l_iss1],
            "note": "Checked at counter",
        },
        headers=CSRF,
    )
    assert batch.status_code == 200
    body = batch.json()
    assert body["total"] == 5
    assert body["succeeded_count"] == 2
    assert body["failed_count"] == 3

    # Verify caller order is preserved even when IDs are supplied in descending order
    assert [r["loan_id"] for r in body["results"]] == [l_iss1, l_iss2, l_ret, l_req, unknown_id]

    by_id = {row["loan_id"]: row for row in body["results"]}
    assert by_id[l_iss1]["ok"] is True
    assert by_id[l_iss2]["ok"] is True
    assert by_id[l_ret]["ok"] is False
    assert "returned" in by_id[l_ret]["message"].lower()
    assert by_id[l_req]["ok"] is False
    assert "requested" in by_id[l_req]["message"].lower()
    assert by_id[unknown_id]["ok"] is False
    assert by_id[unknown_id]["message"] == "not found"

    # Both valid loans committed and recorded the note event
    d1 = client.get(f"/api/loans/{l_iss1}").json()
    d2 = client.get(f"/api/loans/{l_iss2}").json()
    assert d1["status"] == "returned"
    assert d2["status"] == "returned"
    assert d1["events"][-1]["note"] == "Checked at counter"


def test_export_issued_loans_csv_and_formula_safety(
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
        name="=SUM(1,2)",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    it_out = _create_item(client, "EXP-1", "+cmd|calc")
    it_over = _create_item(client, "EXP-2", "@EvilTitle")
    it_ret = _create_item(client, "EXP-3", "Returned Excluded")

    today = today_local(fixed_clock.now(), get_settings().tz)
    l_over = client.post(
        "/api/loans",
        json={
            "item_id": it_over,
            "borrower_id": member.id,
            "due_date": today.isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    l_ret = client.post(
        "/api/loans",
        json={
            "item_id": it_ret,
            "borrower_id": member.id,
            "due_date": (today + timedelta(days=5)).isoformat(),
        },
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{l_ret}/return", headers=CSRF).status_code == 200

    fixed_clock.set(fixed_clock.now() + timedelta(days=1))
    next_today = today_local(fixed_clock.now(), get_settings().tz)
    l_out = client.post(
        "/api/loans",
        json={
            "item_id": it_out,
            "borrower_id": member.id,
            "due_date": (next_today + timedelta(days=4)).isoformat(),
        },
        headers=CSRF,
    ).json()["id"]

    # Member forbidden
    _login(client, member.email)
    assert client.get("/api/loans/export.csv").status_code == 403

    _login(client, "lib@example.com")
    resp = client.get("/api/loans/export.csv")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert 'filename="loans-out.csv"' in resp.headers["content-disposition"]

    parsed = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(parsed) == 2
    by_code = {r["item_code"]: r for r in parsed}
    assert set(by_code.keys()) == {"EXP-1", "EXP-2"}
    assert by_code["EXP-1"]["loan_id"] == str(l_out)
    assert by_code["EXP-1"]["status"] == "issued"
    assert by_code["EXP-1"]["item_title"] == "'+cmd|calc"
    assert by_code["EXP-1"]["borrower_name"] == "'=SUM(1,2)"
    assert by_code["EXP-2"]["loan_id"] == str(l_over)
    assert by_code["EXP-2"]["status"] == "overdue"
    assert by_code["EXP-2"]["item_title"] == "'@EvilTitle"

    # Helper checks text vs negative/numeric sanity
    assert sanitize_csv_text("-1+1") == "'-1+1"
    assert sanitize_csv_text("\t123") == "'\t123"
    assert sanitize_csv_text("Normal Lens") == "Normal Lens"
