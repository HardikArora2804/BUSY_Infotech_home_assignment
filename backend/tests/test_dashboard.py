from datetime import UTC, datetime, timedelta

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


def test_dashboard_metrics_week_boundaries_8_week_zeros_and_roles(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    # Start in mid-October 2026 so returns span multiple local weeks up to Dec 2026
    fixed_clock.set(datetime(2026, 11, 16, 10, 0, tzinfo=UTC))  # Monday Nov 16 IST

    lib1 = create_test_user(
        db_session,
        email="kiran@example.com",
        name="Kiran Deshmukh",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    lib2 = create_test_user(
        db_session,
        email="ananya@example.com",
        name="Ananya Iyer",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    member = create_test_user(
        db_session,
        email="sneha@example.com",
        name="Sneha Pillai",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, lib1.email)
    it_shared = _create_item(client, "DSH-1", "Shared Camera")
    it_unassigned = _create_item(client, "DSH-2", "Unassigned Mic")
    it_over = _create_item(client, "DSH-3", "Overdue Tripod")
    it_arch = _create_item(client, "DSH-4", "Archived Spare")

    # Assign shared item to BOTH librarians; archive DSH-4
    assert (
        client.put(
            f"/api/items/{it_shared}/custodians",
            json={"librarian_ids": [lib1.id, lib2.id]},
            headers=CSRF,
        ).status_code
        == 200
    )
    assert client.post(f"/api/items/{it_arch}/archive", headers=CSRF).status_code == 200

    # Return #1: in week of Mon Nov 16 IST
    due_nov = (today_local(fixed_clock.now(), get_settings().tz) + timedelta(days=3)).isoformat()
    l_w1 = client.post(
        "/api/loans",
        json={"item_id": it_shared, "borrower_id": member.id, "due_date": due_nov},
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{l_w1}/return", headers=CSRF).status_code == 200

    # Jump 20 days forward (beyond 7-day session TTL) and sign back in:
    # 2026-12-06 18:25 UTC == Sunday 2026-12-06 23:55 IST (belongs to Nov 30 week!)
    fixed_clock.set(datetime(2026, 12, 6, 18, 25, tzinfo=UTC))
    _login(client, lib1.email)
    l_sun_ist = client.post(
        "/api/loans",
        json={"item_id": it_shared, "borrower_id": member.id, "due_date": "2026-12-10"},
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{l_sun_ist}/return", headers=CSRF).status_code == 200

    # Advance 10 minutes -> Sunday 2026-12-06 18:35 UTC == Monday 2026-12-07 00:05 IST (THIS week!)
    fixed_clock.set(datetime(2026, 12, 6, 18, 35, tzinfo=UTC))
    l_mon_ist = client.post(
        "/api/loans",
        json={"item_id": it_shared, "borrower_id": member.id, "due_date": "2026-12-10"},
        headers=CSRF,
    ).json()["id"]
    assert client.post(f"/api/loans/{l_mon_ist}/return", headers=CSRF).status_code == 200

    # Now issue one overdue loan and one on-time loan at Dec 9 2026
    fixed_clock.set(datetime(2026, 12, 8, 9, 0, tzinfo=UTC))
    assert (
        client.post(
            "/api/loans",
            json={"item_id": it_over, "borrower_id": member.id, "due_date": "2026-12-08"},
            headers=CSRF,
        ).status_code
        == 201
    )

    fixed_clock.set(datetime(2026, 12, 9, 9, 0, tzinfo=UTC))
    assert (
        client.post(
            "/api/loans",
            json={"item_id": it_unassigned, "borrower_id": member.id, "due_date": "2026-12-14"},
            headers=CSRF,
        ).status_code
        == 201
    )

    dash_resp = client.get("/api/dashboard")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()

    # Headline counts match /api/loans list totals
    issued_list_total = client.get("/api/loans", params={"status": "issued"}).json()["total"]
    overdue_list_total = client.get("/api/loans", params={"status": "overdue"}).json()["total"]
    assert dash["items_out"] == 2 == issued_list_total
    assert dash["items_overdue"] == 1 == overdue_list_total
    assert dash["returned_this_week"] == 1
    assert dash["total_items"] == 3
    assert dash["archived_items"] == 1

    # Status breakdown sums across all 5 loans (1 issued, 1 overdue, 3 returned)
    by_status = {row["status"]: row["count"] for row in dash["status_breakdown"]}
    assert by_status == {
        "requested": 0,
        "issued": 1,
        "overdue": 1,
        "returned": 3,
        "lost": 0,
        "cancelled": 0,
    }

    # Weekly returns always has 8 Monday points, zero weeks included
    weeks = dash["returns_by_week"]
    assert len(weeks) == 8
    by_week = {pt["week_start"]: pt["returned_count"] for pt in weeks}
    assert by_week["2026-11-16"] == 1
    assert by_week["2026-11-23"] == 0
    assert by_week["2026-11-30"] == 1
    assert by_week["2026-12-07"] == 1
    assert sum(by_week.values()) == 3

    # Custodian breakdown: shared item (3 returned loans) counts for BOTH lib1 and lib2;
    # unassigned items hold 1 issued + 1 overdue
    by_cust = {row["librarian_name"]: row for row in dash["custodian_breakdown"]}
    assert by_cust["Kiran Deshmukh"]["returned"] == 3
    assert by_cust["Ananya Iyer"]["returned"] == 3
    assert by_cust["Unassigned"]["issued"] == 1
    assert by_cust["Unassigned"]["overdue"] == 1
    assert by_cust["Unassigned"]["total"] == 2

    # Member receives headline counts + status_breakdown only
    _login(client, member.email)
    mem_dash = client.get("/api/dashboard").json()
    assert mem_dash["items_out"] == 2
    assert mem_dash["status_breakdown"] == dash["status_breakdown"]
    assert mem_dash["custodian_breakdown"] is None
    assert mem_dash["returns_by_week"] is None
