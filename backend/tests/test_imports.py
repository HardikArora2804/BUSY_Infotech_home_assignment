from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import UserRole
from tests.conftest import FixedClock, create_test_user

CSRF = {"X-Requested-With": "fetch"}
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


def _login(client: TestClient, email: str, password: str = "pass1234") -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=CSRF,
    )
    assert resp.status_code == 200


def test_import_sample_valid_and_mixed_error_csvs(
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

    valid_bytes = (SAMPLES_DIR / "items_valid.csv").read_bytes()
    resp_valid = client.post(
        "/api/items/import",
        files={"file": ("items_valid.csv", valid_bytes, "text/csv")},
        headers=CSRF,
    )
    assert resp_valid.status_code == 200
    body_valid = resp_valid.json()
    assert body_valid["total_rows"] == 5
    assert body_valid["imported_count"] == 5
    assert body_valid["error_count"] == 0
    assert all(r["ok"] for r in body_valid["results"])

    mixed_bytes = (SAMPLES_DIR / "items_with_errors.csv").read_bytes()
    resp_mixed = client.post(
        "/api/items/import",
        files={"file": ("items_with_errors.csv", mixed_bytes, "text/csv")},
        headers=CSRF,
    )
    assert resp_mixed.status_code == 200
    body_mixed = resp_mixed.json()
    assert body_mixed["total_rows"] == 5
    assert body_mixed["imported_count"] == 2
    assert body_mixed["error_count"] == 3

    by_line = {row["line"]: row for row in body_mixed["results"]}
    assert by_line[2]["ok"] is True
    assert by_line[2]["code"] == "IMP-01"
    assert by_line[3]["ok"] is False
    assert by_line[4]["ok"] is False
    assert by_line[5]["ok"] is False
    assert "Duplicate" in by_line[5]["errors"][0]
    assert by_line[6]["ok"] is True
    assert by_line[6]["code"] == "IMP-03"

    # Valid rows from the mixed import persisted alongside items_valid.csv (5 + 2 = 7)
    catalogue = client.get("/api/items").json()
    assert catalogue["total"] == 7


def test_import_bom_db_duplicates_encoding_and_auth(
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
    assert (
        client.post(
            "/api/items",
            json={"code": "EX-01", "title": "Existing Light", "category": "Lighting"},
            headers=CSRF,
        ).status_code
        == 201
    )

    # UTF-8 with BOM + one DB duplicate + one valid lowercase row
    csv_bom = (
        "\ufeffcode,title,category\nex-01,Dup Code,Lighting\n new-02 , Boom Mic ,Audio\n"
    ).encode("utf-8")
    res_bom = client.post(
        "/api/items/import",
        files={"file": ("bom.csv", csv_bom, "text/csv")},
        headers=CSRF,
    )
    assert res_bom.status_code == 200
    data_bom = res_bom.json()
    assert data_bom["imported_count"] == 1
    assert data_bom["error_count"] == 1
    assert data_bom["results"][0]["ok"] is False
    assert "already exists" in data_bom["results"][0]["errors"][0]
    assert data_bom["results"][1]["ok"] is True
    assert data_bom["results"][1]["code"] == "NEW-02"

    # Bad encoding (latin-1 / cp1252) -> 422
    bad_bytes = b"code,title,category\nBAD-1,Cam\xe9ra,Cameras\n"
    res_enc = client.post(
        "/api/items/import",
        files={"file": ("bad.csv", bad_bytes, "text/csv")},
        headers=CSRF,
    )
    assert res_enc.status_code == 422
    assert res_enc.json()["code"] == "INVALID_ENCODING"
    assert "UTF-8" in res_enc.json()["message"]

    # Header-only CSV -> 422
    res_empty = client.post(
        "/api/items/import",
        files={"file": ("empty.csv", b"code,title,category\n", "text/csv")},
        headers=CSRF,
    )
    assert res_empty.status_code == 422
    assert res_empty.json()["code"] == "EMPTY_CSV"

    # Missing CSRF header -> 403
    no_csrf = client.post(
        "/api/items/import",
        files={"file": ("x.csv", b"code,title,category\nA,B,C\n", "text/csv")},
    )
    assert no_csrf.status_code == 403

    # Member forbidden -> 403
    _login(client, member.email)
    mem_resp = client.post(
        "/api/items/import",
        files={"file": ("x.csv", b"code,title,category\nA,B,C\n", "text/csv")},
        headers=CSRF,
    )
    assert mem_resp.status_code == 403
