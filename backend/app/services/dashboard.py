from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Text, and_, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.domain.loan_rules import EffectiveLoanStatus, LoanStatus
from app.models import Item, ItemCustodian, Loan, User, UserRole
from app.schemas.dashboard import (
    CustodianBreakdownRowOut,
    DashboardOut,
    StatusCountOut,
    WeeklyReturnPointOut,
)

STATUS_DISPLAY_ORDER = (
    EffectiveLoanStatus.REQUESTED,
    EffectiveLoanStatus.ISSUED,
    EffectiveLoanStatus.OVERDUE,
    EffectiveLoanStatus.RETURNED,
    EffectiveLoanStatus.LOST,
    EffectiveLoanStatus.CANCELLED,
)


def _effective_status_expr(today: date):
    return case(
        (
            and_(Loan.status == LoanStatus.ISSUED.value, Loan.due_date < today),
            literal(EffectiveLoanStatus.OVERDUE.value),
        ),
        else_=cast(Loan.status, Text),
    )


def get_dashboard(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    tz: ZoneInfo,
) -> DashboardOut:
    # Headline counts
    items_out = (
        db.scalar(
            select(func.count())
            .select_from(Loan)
            .where(Loan.status == LoanStatus.ISSUED.value)
        )
        or 0
    )
    items_overdue = (
        db.scalar(
            select(func.count())
            .select_from(Loan)
            .where(Loan.status == LoanStatus.ISSUED.value, Loan.due_date < today)
        )
        or 0
    )

    monday_local = today - timedelta(days=today.weekday())
    week_start_utc = datetime.combine(monday_local, time.min, tzinfo=tz).astimezone(UTC)
    returned_this_week = (
        db.scalar(
            select(func.count())
            .select_from(Loan)
            .where(
                Loan.status == LoanStatus.RETURNED.value,
                Loan.closed_at >= week_start_utc,
                Loan.closed_at <= now,
            )
        )
        or 0
    )

    total_items = (
        db.scalar(select(func.count()).select_from(Item).where(Item.archived_at.is_(None))) or 0
    )
    archived_items = (
        db.scalar(select(func.count()).select_from(Item).where(Item.archived_at.is_not(None)))
        or 0
    )

    eff_expr = _effective_status_expr(today).label("eff_status")
    status_rows = db.execute(
        select(eff_expr, func.count()).select_from(Loan).group_by(eff_expr)
    ).all()
    status_map = {str(eff): int(cnt) for eff, cnt in status_rows}
    status_breakdown = [
        StatusCountOut(status=st, count=status_map.get(st.value, 0))
        for st in STATUS_DISPLAY_ORDER
    ]

    if actor.role != UserRole.LIBRARIAN:
        return DashboardOut(
            items_out=items_out,
            items_overdue=items_overdue,
            returned_this_week=returned_this_week,
            total_items=total_items,
            archived_items=archived_items,
            status_breakdown=status_breakdown,
            custodian_breakdown=None,
            returns_by_week=None,
        )

    # Librarian-only: loans by custodian x effective status (items with 2 custodians count twice)
    librarians = db.scalars(
        select(User).where(User.role == UserRole.LIBRARIAN).order_by(User.name.asc(), User.id.asc())
    ).all()
    custodian_counts: dict[int | None, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    cust_rows = db.execute(
        select(ItemCustodian.librarian_id, eff_expr, func.count())
        .select_from(Loan)
        .outerjoin(ItemCustodian, ItemCustodian.item_id == Loan.item_id)
        .group_by(ItemCustodian.librarian_id, eff_expr)
    ).all()
    for lib_id, eff, cnt in cust_rows:
        custodian_counts[lib_id][str(eff)] += int(cnt)

    def _build_cust_row(lib_id: int | None, name: str) -> CustodianBreakdownRowOut:
        bucket = custodian_counts[lib_id]
        req = bucket[EffectiveLoanStatus.REQUESTED.value]
        iss = bucket[EffectiveLoanStatus.ISSUED.value]
        over = bucket[EffectiveLoanStatus.OVERDUE.value]
        ret = bucket[EffectiveLoanStatus.RETURNED.value]
        lost = bucket[EffectiveLoanStatus.LOST.value]
        can = bucket[EffectiveLoanStatus.CANCELLED.value]
        return CustodianBreakdownRowOut(
            librarian_id=lib_id,
            librarian_name=name,
            requested=req,
            issued=iss,
            overdue=over,
            returned=ret,
            lost=lost,
            cancelled=can,
            total=req + iss + over + ret + lost + can,
        )

    custodian_breakdown = [_build_cust_row(lib.id, lib.name) for lib in librarians]
    custodian_breakdown.append(_build_cust_row(None, "Unassigned"))

    # Returns per week across the last 8 local Monday-start weeks, filling zeros in Python
    week_starts = [monday_local - timedelta(weeks=offset) for offset in range(7, -1, -1)]
    window_start_utc = datetime.combine(week_starts[0], time.min, tzinfo=tz).astimezone(UTC)
    wk_col = func.date_trunc("week", Loan.closed_at, tz.key).label("wk")
    weekly_rows = db.execute(
        select(wk_col, func.count())
        .select_from(Loan)
        .where(
            Loan.status == LoanStatus.RETURNED.value,
            Loan.closed_at >= window_start_utc,
            Loan.closed_at <= now,
        )
        .group_by(wk_col)
    ).all()

    weekly_map: dict[date, int] = {}
    for wk_dt, cnt in weekly_rows:
        wk_local_date = wk_dt.astimezone(tz).date()
        weekly_map[wk_local_date] = int(cnt)

    returns_by_week = [
        WeeklyReturnPointOut(week_start=wk_date, returned_count=weekly_map.get(wk_date, 0))
        for wk_date in week_starts
    ]

    return DashboardOut(
        items_out=items_out,
        items_overdue=items_overdue,
        returned_this_week=returned_this_week,
        total_items=total_items,
        archived_items=archived_items,
        status_breakdown=status_breakdown,
        custodian_breakdown=custodian_breakdown,
        returns_by_week=returns_by_week,
    )
