from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Item, UserRole
from tests.conftest import FixedClock, create_test_user

CSRF = {"X-Requested-With": "fetch"}


def _login(client: TestClient, email: str, password: str = "pass1234") -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=CSRF,
    )
    assert resp.status_code == 200


def test_create_item_normalizes_code_and_rejects_duplicate_409(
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
    _login(client, "lib@example.com")

    created = client.post(
        "/api/items",
        json={"code": " cam-01 ", "title": "Sony Alpha A7", "category": "Cameras"},
        headers=CSRF,
    )
    assert created.status_code == 201
    assert created.json()["code"] == "CAM-01"
    assert created.json()["availability"] == "available"

    duplicate = client.post(
        "/api/items",
        json={"code": "CAM-01", "title": "Another Camera", "category": "Cameras"},
        headers=CSRF,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "ITEM_CODE_EXISTS"


def test_member_forbidden_on_librarian_item_and_user_routes(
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
    create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = client.post(
        "/api/items",
        json={"code": "MIC-01", "title": "Rode Shotgun Mic", "category": "Audio"},
        headers=CSRF,
    ).json()["id"]

    _login(client, "mem@example.com")
    assert client.post(
        "/api/items",
        json={"code": "MIC-02", "title": "Other Mic", "category": "Audio"},
        headers=CSRF,
    ).status_code == 403
    assert client.patch(
        f"/api/items/{item_id}",
        json={"title": "Hacked"},
        headers=CSRF,
    ).status_code == 403
    assert client.post(f"/api/items/{item_id}/archive", headers=CSRF).status_code == 403
    assert client.post(f"/api/items/{item_id}/restore", headers=CSRF).status_code == 403
    assert client.put(
        f"/api/items/{item_id}/custodians",
        json={"librarian_ids": []},
        headers=CSRF,
    ).status_code == 403
    assert client.get("/api/me/custodian-items").status_code == 403
    assert client.get("/api/users").status_code == 403


def test_member_cannot_see_archived_items_in_list_or_detail(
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
    create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "lib@example.com")
    item_id = client.post(
        "/api/items",
        json={"code": "PROJ-01", "title": "Epson Projector", "category": "Projectors"},
        headers=CSRF,
    ).json()["id"]
    archived = client.post(f"/api/items/{item_id}/archive", headers=CSRF)
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None

    assert client.get("/api/items?include_archived=true").json()["total"] == 1
    assert client.get(f"/api/items/{item_id}").status_code == 200

    _login(client, "mem@example.com")
    assert client.get("/api/items?include_archived=true").json()["total"] == 0
    assert client.get(f"/api/items/{item_id}").status_code == 404

    _login(client, "lib@example.com")
    restored = client.post(f"/api/items/{item_id}/restore", headers=CSRF)
    assert restored.status_code == 200
    assert restored.json()["archived_at"] is None

    _login(client, "mem@example.com")
    assert client.get(f"/api/items/{item_id}").status_code == 200


def test_non_librarian_or_unknown_custodian_returns_422(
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
    item_id = client.post(
        "/api/items",
        json={"code": "TRIP-01", "title": "Manfrotto Tripod", "category": "Support"},
        headers=CSRF,
    ).json()["id"]

    bad_role = client.put(
        f"/api/items/{item_id}/custodians",
        json={"librarian_ids": [member.id]},
        headers=CSRF,
    )
    assert bad_role.status_code == 422

    unknown_user = client.put(
        f"/api/items/{item_id}/custodians",
        json={"librarian_ids": [999999]},
        headers=CSRF,
    )
    assert unknown_user.status_code == 422


def test_assign_custodians_and_my_custodian_items(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    lib1 = create_test_user(
        db_session,
        email="kiran@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    lib2 = create_test_user(
        db_session,
        email="tara@example.com",
        name="Tara",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    create_test_user(
        db_session,
        email="mem@example.com",
        name="Sneha",
        role=UserRole.MEMBER,
        now=fixed_clock.now(),
    )

    _login(client, "kiran@example.com")
    librarians_resp = client.get("/api/users?role=librarian")
    assert librarians_resp.status_code == 200
    assert {u["id"] for u in librarians_resp.json()} == {lib1.id, lib2.id}

    item1 = client.post(
        "/api/items",
        json={"code": "LENS-01", "title": "50mm Prime", "category": "Lenses"},
        headers=CSRF,
    ).json()["id"]
    item2 = client.post(
        "/api/items",
        json={"code": "LENS-02", "title": "85mm Prime", "category": "Lenses"},
        headers=CSRF,
    ).json()["id"]

    assigned = client.put(
        f"/api/items/{item1}/custodians",
        json={"librarian_ids": [lib1.id, lib1.id, lib2.id]},
        headers=CSRF,
    )
    assert assigned.status_code == 200
    assert [c["id"] for c in assigned.json()["custodians"]] == [lib1.id, lib2.id]

    client.put(
        f"/api/items/{item2}/custodians",
        json={"librarian_ids": [lib2.id]},
        headers=CSRF,
    )

    kiran_items = client.get("/api/me/custodian-items").json()
    assert kiran_items["total"] == 1
    assert kiran_items["rows"][0]["code"] == "LENS-01"

    _login(client, "tara@example.com")
    tara_items = client.get("/api/me/custodian-items").json()
    assert tara_items["total"] == 2


def test_catalogue_search_escapes_wildcards_and_filters_availability(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="kiran@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    _login(client, "kiran@example.com")

    client.post(
        "/api/items",
        json={"code": "BAT-100", "title": "100% Battery Pack", "category": "Power"},
        headers=CSRF,
    )
    client.post(
        "/api/items",
        json={"code": "BAT-200", "title": "USB_C Charger", "category": "Power"},
        headers=CSRF,
    )
    missing_item = Item(
        code="DRONE-01",
        title="DJI Mini",
        category="Drones",
        missing_since=fixed_clock.now(),
        created_at=fixed_clock.now(),
        updated_at=fixed_clock.now(),
    )
    tx = db_session.begin_nested() if db_session.in_transaction() else db_session.begin()
    with tx:
        db_session.add(missing_item)
        db_session.flush()

    pct_search = client.get("/api/items?q=100%25").json()
    assert pct_search["total"] == 1
    assert pct_search["rows"][0]["code"] == "BAT-100"

    underscore_search = client.get("/api/items?q=USB_C").json()
    assert underscore_search["total"] == 1
    assert underscore_search["rows"][0]["code"] == "BAT-200"

    missing_only = client.get("/api/items?availability=missing").json()
    assert missing_only["total"] == 1
    assert missing_only["rows"][0]["code"] == "DRONE-01"


def test_update_item_duplicate_code_returns_409(
    client: TestClient,
    db_session: Session,
    fixed_clock: FixedClock,
) -> None:
    create_test_user(
        db_session,
        email="kiran@example.com",
        name="Kiran",
        role=UserRole.LIBRARIAN,
        now=fixed_clock.now(),
    )
    _login(client, "kiran@example.com")

    first = client.post(
        "/api/items",
        json={"code": "CAM-10", "title": "Sony A7", "category": "Cameras"},
        headers=CSRF,
    )
    second = client.post(
        "/api/items",
        json={"code": "CAM-11", "title": "Canon R6", "category": "Cameras"},
        headers=CSRF,
    )
    assert first.status_code == 201 and second.status_code == 201
    second_id = second.json()["id"]

    conflict = client.patch(
        f"/api/items/{second_id}",
        json={"code": "cam-10"},
        headers=CSRF,
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "ITEM_CODE_EXISTS"
    assert "CAM-10" in conflict.json()["message"]
