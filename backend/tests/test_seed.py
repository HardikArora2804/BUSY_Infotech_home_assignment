from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import today_local
from app.config import get_settings
from app.models import Item, ItemCustodian, LoanEvent, User, UserRole
from app.seed import DEMO_LIBRARIANS, DEMO_MEMBERS, seed_demo
from app.services import alerts as alerts_service
from app.services import dashboard as dashboard_service
from app.services import loans as loans_service


def test_seed_demo_populates_realistic_multi_week_history(db_session: Session) -> None:
    anchor = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
    tz = get_settings().tz

    first = seed_demo(db_session, anchor, tz)
    assert first["skipped"] == 0
    assert first["users"] == len(DEMO_LIBRARIANS) + len(DEMO_MEMBERS)
    assert first["items"] == 50

    # Re-running without --reset is idempotent
    second = seed_demo(db_session, anchor, tz)
    assert second["skipped"] == 1

    librarian = db_session.scalar(
        select(User).where(User.email == "kiran.deshmukh@example.com")
    )
    assert librarian is not None and librarian.role == UserRole.LIBRARIAN

    today = today_local(anchor, tz)
    dash = dashboard_service.get_dashboard(db_session, librarian, anchor, today, tz)
    assert dash.total_items == 48
    assert dash.archived_items == 2
    assert dash.items_overdue >= 2

    # Every effective status represented in seeded history
    by_status = {entry.status.value: entry.count for entry in dash.status_breakdown}
    for st in ("requested", "issued", "overdue", "returned", "lost", "cancelled"):
        assert by_status[st] >= 1

    # 8-week returns include both active weeks and at least 1 empty zero week
    assert dash.returns_by_week is not None
    assert len(dash.returns_by_week) == 8
    assert any(pt.returned_count == 0 for pt in dash.returns_by_week)
    assert sum(pt.returned_count for pt in dash.returns_by_week) >= 15

    # Active overdue alerts exclude the dismissed loan while still showing other overdue loans
    alerts = alerts_service.list_overdue_alerts(db_session, librarian, today)
    assert alerts.count >= 2

    # Item custodians + unassigned items exist
    assert db_session.scalar(select(func.count()).select_from(ItemCustodian)) > 0
    assert db_session.scalar(
        select(func.count()).select_from(Item).where(Item.missing_since.is_not(None))
    ) == 1
    assert (
        db_session.scalar(
            select(func.count()).select_from(LoanEvent).where(LoanEvent.type == "found")
        )
        == 1
    )

    # Smoke-check loan list search works on seeded data
    reissued = loans_service.list_loans(db_session, librarian, today, q="CAM-05")
    assert reissued.total == 2
