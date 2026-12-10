from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.loan_rules import LoanStatus
from app.errors import DomainError
from app.models import AlertDismissal, Item, Loan, User, UserRole
from app.schemas.alerts import AlertCountOut, AlertListOut, DismissAlertOut, OverdueAlertOut
from app.schemas.loans import LoanBorrowerOut, LoanItemRefOut


def list_overdue_alerts(db: Session, actor: User, today: date) -> AlertListOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can view overdue alerts.", http_status=403)

    rows = db.execute(
        select(Loan, Item, User)
        .join(Item, Item.id == Loan.item_id)
        .join(User, User.id == Loan.borrower_id)
        .outerjoin(AlertDismissal, AlertDismissal.loan_id == Loan.id)
        .where(
            Loan.status == LoanStatus.ISSUED.value,
            Loan.due_date < today,
            AlertDismissal.loan_id.is_(None),
        )
        .order_by(Loan.due_date.asc(), Loan.id.asc())
    ).all()

    alerts = [
        OverdueAlertOut(
            loan_id=loan.id,
            item=LoanItemRefOut.model_validate(item),
            borrower=LoanBorrowerOut.model_validate(borrower),
            issued_at=loan.issued_at,  # type: ignore[arg-type]
            due_date=loan.due_date,  # type: ignore[arg-type]
            days_overdue=(today - loan.due_date).days,  # type: ignore[operator]
        )
        for loan, item, borrower in rows
    ]
    return AlertListOut(alerts=alerts, count=len(alerts))


def get_alert_count(db: Session, actor: User, today: date) -> AlertCountOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can view alert counts.", http_status=403)

    count = (
        db.scalar(
            select(func.count())
            .select_from(Loan)
            .outerjoin(AlertDismissal, AlertDismissal.loan_id == Loan.id)
            .where(
                Loan.status == LoanStatus.ISSUED.value,
                Loan.due_date < today,
                AlertDismissal.loan_id.is_(None),
            )
        )
        or 0
    )
    return AlertCountOut(count=count)


def dismiss_alert(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
) -> DismissAlertOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can dismiss alerts.", http_status=403)

    loan = db.get(Loan, loan_id)
    if loan is None:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)

    is_overdue = (
        loan.status == LoanStatus.ISSUED.value
        and loan.due_date is not None
        and loan.due_date < today
    )
    if not is_overdue:
        raise DomainError(
            "LOAN_NOT_OVERDUE",
            f"Loan #{loan.id} is not currently overdue and cannot be dismissed as an alert.",
            http_status=409,
        )

    db.execute(
        insert(AlertDismissal)
        .values(loan_id=loan.id, dismissed_by=actor.id, dismissed_at=now)
        .on_conflict_do_nothing(index_elements=[AlertDismissal.loan_id])
    )
    db.flush()
    return DismissAlertOut(loan_id=loan.id, dismissed=True)
