import csv
import io
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.csv_rows import sanitize_csv_text
from app.domain.loan_rules import (
    EffectiveLoanStatus,
    LoanAction,
    LoanEventType,
    LoanStatus,
    allowed_actions,
    compute_effective_status,
    validate_transition,
)
from app.errors import DomainError
from app.models import Item, Loan, LoanEvent, User, UserRole
from app.schemas.items import ItemDetailOut
from app.schemas.loans import (
    BulkReturnItemOut,
    BulkReturnReportOut,
    LoanBorrowerOut,
    LoanDetailOut,
    LoanEventOut,
    LoanItemRefOut,
    LoanListOut,
    LoanRowOut,
    LoanSortField,
    SortDir,
)
from app.services import items as items_service
from app.services.sql_utils import escape_like

OPEN_LOAN_STATUSES = (LoanStatus.REQUESTED.value, LoanStatus.ISSUED.value)


def _raise_open_loan_conflict(db: Session, item: Item, actor: User) -> None:
    row = db.execute(
        select(Loan, User)
        .join(User, User.id == Loan.borrower_id)
        .where(Loan.item_id == item.id, Loan.status.in_(OPEN_LOAN_STATUSES))
    ).first()
    if row is None:
        raise DomainError(
            "ITEM_UNAVAILABLE",
            f"Item {item.code} already has an open loan.",
            http_status=409,
        )
    open_loan, borrower = row
    if actor.role == UserRole.LIBRARIAN:
        if open_loan.status == LoanStatus.REQUESTED.value:
            msg = f"Item {item.code} already has an open request by {borrower.name}."
        else:
            due = open_loan.due_date.isoformat() if open_loan.due_date else "unknown"
            msg = f"Item {item.code} is already issued to {borrower.name} (due {due})."
    else:
        if open_loan.status == LoanStatus.REQUESTED.value:
            msg = f"Item {item.code} is currently requested and unavailable."
        else:
            due = open_loan.due_date.isoformat() if open_loan.due_date else "unknown"
            msg = f"Item {item.code} is currently out, due {due}."
    raise DomainError("ITEM_UNAVAILABLE", msg, http_status=409)


def _ensure_item_borrowable(db: Session, item_id: int, actor: User) -> Item:
    # Lock the item row so concurrent archive / lost updates cannot race with request or issue.
    item = db.scalar(select(Item).where(Item.id == item_id).with_for_update())
    if item is None:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)
    if item.archived_at is not None:
        if actor.role != UserRole.LIBRARIAN:
            raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)
        raise DomainError(
            "ITEM_ARCHIVED",
            f"Item {item.code} is archived and cannot be loaned.",
            http_status=409,
        )
    if item.missing_since is not None:
        raise DomainError(
            "ITEM_MISSING",
            f"Item {item.code} is marked missing and cannot be requested or issued.",
            http_status=409,
        )
    return item


def _check_due_date(due_date: date, today: date) -> None:
    if due_date < today:
        raise DomainError(
            "INVALID_DUE_DATE",
            "Due date cannot be in the past.",
            http_status=422,
        )


def _handle_open_loan_integrity(
    exc: IntegrityError,
    db: Session,
    item: Item,
    actor: User,
) -> None:
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if constraint == "one_open_loan_per_item" or "one_open_loan_per_item" in str(exc.orig):
        _raise_open_loan_conflict(db, item, actor)
    raise exc


def _record_event(
    db: Session,
    *,
    loan_id: int,
    event_type: LoanEventType,
    actor_id: int,
    occurred_at: datetime,
    note: str | None = None,
) -> None:
    db.add(
        LoanEvent(
            loan_id=loan_id,
            type=event_type.value,
            actor_id=actor_id,
            note=note,
            occurred_at=occurred_at,
        )
    )


def get_loan_detail(db: Session, actor: User, today: date, loan_id: int) -> LoanDetailOut:
    row = db.execute(
        select(Loan, Item, User)
        .join(Item, Item.id == Loan.item_id)
        .join(User, User.id == Loan.borrower_id)
        .where(Loan.id == loan_id)
    ).first()
    if row is None:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)
    loan, item, borrower = row
    if actor.role != UserRole.LIBRARIAN and loan.borrower_id != actor.id:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)

    event_rows = db.execute(
        select(LoanEvent, User)
        .join(User, User.id == LoanEvent.actor_id)
        .where(LoanEvent.loan_id == loan.id)
        .order_by(LoanEvent.occurred_at.asc(), LoanEvent.id.asc())
    ).all()

    status_enum = LoanStatus(loan.status)
    return LoanDetailOut(
        id=loan.id,
        item=LoanItemRefOut.model_validate(item),
        borrower=LoanBorrowerOut.model_validate(borrower),
        status=status_enum,
        effective_status=compute_effective_status(status_enum, loan.due_date, today),
        requested_at=loan.requested_at,
        issued_at=loan.issued_at,
        due_date=loan.due_date,
        closed_at=loan.closed_at,
        events=[
            LoanEventOut(
                id=ev.id,
                type=LoanEventType(ev.type),
                actor_id=ev.actor_id,
                actor_name=ev_actor.name,
                note=ev.note,
                occurred_at=ev.occurred_at,
            )
            for ev, ev_actor in event_rows
        ],
        allowed_actions=allowed_actions(
            status=status_enum,
            borrower_id=loan.borrower_id,
            actor_id=actor.id,
            actor_role=actor.role,
        ),
    )


def request_loan(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    *,
    item_id: int,
) -> LoanDetailOut:
    item = _ensure_item_borrowable(db, item_id, actor)
    existing_open = db.scalar(
        select(Loan.id).where(Loan.item_id == item.id, Loan.status.in_(OPEN_LOAN_STATUSES))
    )
    if existing_open is not None:
        _raise_open_loan_conflict(db, item, actor)

    loan = Loan(
        item_id=item.id,
        borrower_id=actor.id,
        status=LoanStatus.REQUESTED.value,
        requested_at=now,
    )
    try:
        with db.begin_nested():
            db.add(loan)
            db.flush()
            _record_event(
                db,
                loan_id=loan.id,
                event_type=LoanEventType.REQUESTED,
                actor_id=actor.id,
                occurred_at=now,
            )
            db.flush()
    except IntegrityError as exc:
        _handle_open_loan_integrity(exc, db, item, actor)

    return get_loan_detail(db, actor, today, loan.id)


def create_direct_loan(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    *,
    item_id: int,
    borrower_id: int,
    due_date: date,
    note: str | None = None,
) -> LoanDetailOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can create direct loans.", http_status=403)
    _check_due_date(due_date, today)
    borrower = db.get(User, borrower_id)
    if borrower is None:
        raise DomainError("USER_NOT_FOUND", "Borrower not found.", http_status=422)

    item = _ensure_item_borrowable(db, item_id, actor)
    existing_open = db.scalar(
        select(Loan.id).where(Loan.item_id == item.id, Loan.status.in_(OPEN_LOAN_STATUSES))
    )
    if existing_open is not None:
        _raise_open_loan_conflict(db, item, actor)

    loan = Loan(
        item_id=item.id,
        borrower_id=borrower.id,
        status=LoanStatus.ISSUED.value,
        requested_at=now,
        issued_at=now,
        due_date=due_date,
    )
    try:
        with db.begin_nested():
            db.add(loan)
            db.flush()
            _record_event(
                db,
                loan_id=loan.id,
                event_type=LoanEventType.REQUESTED,
                actor_id=actor.id,
                occurred_at=now,
            )
            _record_event(
                db,
                loan_id=loan.id,
                event_type=LoanEventType.ISSUED,
                actor_id=actor.id,
                occurred_at=now,
                note=note,
            )
            db.flush()
    except IntegrityError as exc:
        _handle_open_loan_integrity(exc, db, item, actor)

    return get_loan_detail(db, actor, today, loan.id)


def _load_loan_for_action(db: Session, actor: User, loan_id: int, action: LoanAction) -> Loan:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)
    if actor.role != UserRole.LIBRARIAN and loan.borrower_id != actor.id:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)
    validate_transition(
        status=LoanStatus(loan.status),
        borrower_id=loan.borrower_id,
        actor_id=actor.id,
        actor_role=actor.role,
        action=action,
    )
    return loan


def _apply_conditional_transition(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    action: LoanAction,
    *,
    values: dict[str, object],
    note: str | None = None,
    mark_item_missing: bool = False,
) -> LoanDetailOut:
    loan = _load_loan_for_action(db, actor, loan_id, action)
    spec = validate_transition(
        status=LoanStatus(loan.status),
        borrower_id=loan.borrower_id,
        actor_id=actor.id,
        actor_role=actor.role,
        action=action,
    )
    expected = [s.value for s in spec.from_statuses]
    if action == LoanAction.ISSUE:
        _ensure_item_borrowable(db, loan.item_id, actor)

    updated_id = db.scalar(
        update(Loan)
        .where(Loan.id == loan.id, Loan.status.in_(expected))
        .values(**values)
        .returning(Loan.id)
    )
    if updated_id is None:
        db.refresh(loan)
        raise DomainError(
            "INVALID_LOAN_TRANSITION",
            f"Loan #{loan.id} is now '{loan.status}' and cannot be updated.",
            http_status=409,
        )

    if mark_item_missing:
        db.execute(
            update(Item)
            .where(Item.id == loan.item_id)
            .values(missing_since=now, updated_at=now)
        )

    _record_event(
        db,
        loan_id=loan.id,
        event_type=spec.event_type,
        actor_id=actor.id,
        occurred_at=now,
        note=note if actor.role == UserRole.LIBRARIAN else None,
    )
    db.flush()
    db.expire(loan)
    return get_loan_detail(db, actor, today, loan.id)


def issue_loan(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    *,
    due_date: date,
    note: str | None = None,
) -> LoanDetailOut:
    _check_due_date(due_date, today)
    return _apply_conditional_transition(
        db,
        actor,
        now,
        today,
        loan_id,
        LoanAction.ISSUE,
        values={"status": LoanStatus.ISSUED.value, "issued_at": now, "due_date": due_date},
        note=note,
    )


def return_loan(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    *,
    note: str | None = None,
) -> LoanDetailOut:
    return _apply_conditional_transition(
        db,
        actor,
        now,
        today,
        loan_id,
        LoanAction.RETURN,
        values={"status": LoanStatus.RETURNED.value, "closed_at": now},
        note=note,
    )


def mark_loan_lost(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    *,
    note: str | None = None,
) -> LoanDetailOut:
    return _apply_conditional_transition(
        db,
        actor,
        now,
        today,
        loan_id,
        LoanAction.MARK_LOST,
        values={"status": LoanStatus.LOST.value, "closed_at": now},
        note=note,
        mark_item_missing=True,
    )


def cancel_loan(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    *,
    note: str | None = None,
) -> LoanDetailOut:
    return _apply_conditional_transition(
        db,
        actor,
        now,
        today,
        loan_id,
        LoanAction.CANCEL,
        values={"status": LoanStatus.CANCELLED.value, "closed_at": now},
        note=note,
    )


def mark_item_found(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    item_id: int,
    *,
    note: str | None = None,
) -> ItemDetailOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can mark items found.", http_status=403)

    item = db.get(Item, item_id)
    if item is None:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)

    cleared_id = db.scalar(
        update(Item)
        .where(Item.id == item_id, Item.missing_since.is_not(None))
        .values(missing_since=None, updated_at=now)
        .returning(Item.id)
    )
    if cleared_id is None:
        raise DomainError(
            "ITEM_NOT_MISSING",
            f"Item {item.code} is not currently marked missing.",
            http_status=409,
        )

    lost_loan_id = db.scalar(
        select(Loan.id)
        .where(Loan.item_id == item_id, Loan.status == LoanStatus.LOST.value)
        .order_by(Loan.closed_at.desc().nullslast(), Loan.id.desc())
        .limit(1)
    )
    if lost_loan_id is not None:
        _record_event(
            db,
            loan_id=lost_loan_id,
            event_type=LoanEventType.FOUND,
            actor_id=actor.id,
            occurred_at=now,
            note=note,
        )
    db.flush()
    db.expire(item)
    return items_service.get_item(db, actor, today, item_id)


def add_loan_note(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    loan_id: int,
    *,
    text: str,
) -> LoanDetailOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can add loan notes.", http_status=403)
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise DomainError("LOAN_NOT_FOUND", "Loan not found.", http_status=404)

    _record_event(
        db,
        loan_id=loan.id,
        event_type=LoanEventType.NOTE,
        actor_id=actor.id,
        occurred_at=now,
        note=text,
    )
    db.flush()
    return get_loan_detail(db, actor, today, loan.id)


def list_loans(
    db: Session,
    actor: User,
    today: date,
    *,
    q: str | None = None,
    status: EffectiveLoanStatus | None = None,
    item_id: int | None = None,
    borrower_id: int | None = None,
    sort: LoanSortField = LoanSortField.REQUESTED_AT,
    dir: SortDir = SortDir.DESC,
    page: int = 1,
    page_size: int = 25,
) -> LoanListOut:
    filters: list[ColumnElement[bool]] = []

    # Members can only ever inspect their own loans; ignore any borrower_id filter they send.
    if actor.role != UserRole.LIBRARIAN:
        filters.append(Loan.borrower_id == actor.id)
    elif borrower_id is not None:
        filters.append(Loan.borrower_id == borrower_id)

    if item_id is not None:
        filters.append(Loan.item_id == item_id)

    if status == EffectiveLoanStatus.OVERDUE:
        filters.append(and_(Loan.status == LoanStatus.ISSUED.value, Loan.due_date < today))
    elif status == EffectiveLoanStatus.ISSUED:
        # "issued" includes overdue everywhere so list totals agree with dashboard "out".
        filters.append(Loan.status == LoanStatus.ISSUED.value)
    elif status is not None:
        filters.append(Loan.status == status.value)

    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Item.title.ilike(pattern, escape="\\"),
                Item.code.ilike(pattern, escape="\\"),
                User.name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            )
        )

    effective_status_rank = case(
        (
            and_(Loan.status == LoanStatus.ISSUED.value, Loan.due_date < today),
            1,
        ),
        (Loan.status == LoanStatus.ISSUED.value, 2),
        (Loan.status == LoanStatus.REQUESTED.value, 3),
        (Loan.status == LoanStatus.LOST.value, 4),
        (Loan.status == LoanStatus.RETURNED.value, 5),
        (Loan.status == LoanStatus.CANCELLED.value, 6),
        else_=99,
    )

    is_asc = dir == SortDir.ASC
    if sort == LoanSortField.DUE_DATE:
        primary_order = (
            Loan.due_date.asc().nulls_last() if is_asc else Loan.due_date.desc().nulls_last()
        )
    elif sort == LoanSortField.STATUS:
        primary_order = effective_status_rank.asc() if is_asc else effective_status_rank.desc()
    else:
        primary_order = Loan.requested_at.asc() if is_asc else Loan.requested_at.desc()

    base_stmt = (
        select(Loan, Item, User)
        .join(Item, Item.id == Loan.item_id)
        .join(User, User.id == Loan.borrower_id)
        .where(*filters)
    )
    total = (
        db.scalar(
            select(func.count())
            .select_from(Loan)
            .join(Item, Item.id == Loan.item_id)
            .join(User, User.id == Loan.borrower_id)
            .where(*filters)
        )
        or 0
    )

    offset = (page - 1) * page_size
    rows = db.execute(
        base_stmt.order_by(primary_order, Loan.id.asc()).offset(offset).limit(page_size)
    ).all()

    return LoanListOut(
        rows=[
            LoanRowOut(
                id=loan.id,
                item=LoanItemRefOut.model_validate(item),
                borrower=LoanBorrowerOut.model_validate(borrower),
                status=LoanStatus(loan.status),
                effective_status=compute_effective_status(
                    LoanStatus(loan.status),
                    loan.due_date,
                    today,
                ),
                requested_at=loan.requested_at,
                issued_at=loan.issued_at,
                due_date=loan.due_date,
                closed_at=loan.closed_at,
            )
            for loan, item, borrower in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


MAX_BULK_RETURN_IDS = 200


def bulk_return_loans(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    *,
    loan_ids: list[int],
    note: str | None = None,
) -> BulkReturnReportOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can bulk return loans.", http_status=403)

    deduped_ids = list(dict.fromkeys(loan_ids))
    if not deduped_ids:
        raise DomainError(
            "VALIDATION_ERROR",
            "Select at least one loan to return.",
            http_status=422,
        )
    if len(deduped_ids) > MAX_BULK_RETURN_IDS:
        raise DomainError(
            "TOO_MANY_LOANS",
            f"Bulk return supports at most {MAX_BULK_RETURN_IDS} loans at once.",
            http_status=422,
        )

    results_by_id: dict[int, BulkReturnItemOut] = {}
    succeeded = 0
    # Acquire loan locks in ascending ID order so overlapping batches cannot deadlock.
    for loan_id in sorted(deduped_ids):
        try:
            with db.begin_nested():
                return_loan(db, actor, now, today, loan_id, note=note)
            succeeded += 1
            results_by_id[loan_id] = BulkReturnItemOut(
                loan_id=loan_id,
                ok=True,
                message="Returned.",
            )
        except DomainError as exc:
            msg = "not found" if exc.code == "LOAN_NOT_FOUND" else exc.message
            results_by_id[loan_id] = BulkReturnItemOut(loan_id=loan_id, ok=False, message=msg)

    results = [results_by_id[loan_id] for loan_id in deduped_ids]
    return BulkReturnReportOut(
        total=len(results),
        succeeded_count=succeeded,
        failed_count=len(results) - succeeded,
        results=results,
    )


def export_issued_loans_csv(db: Session, actor: User, today: date) -> str:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can export loans.", http_status=403)

    rows = db.execute(
        select(Loan, Item, User)
        .join(Item, Item.id == Loan.item_id)
        .join(User, User.id == Loan.borrower_id)
        .where(Loan.status == LoanStatus.ISSUED.value)
        .order_by(Loan.due_date.asc().nulls_last(), Loan.id.asc())
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "loan_id",
            "item_code",
            "item_title",
            "category",
            "borrower_name",
            "borrower_email",
            "status",
            "issued_at",
            "due_date",
        ]
    )
    for loan, item, borrower in rows:
        eff = compute_effective_status(LoanStatus(loan.status), loan.due_date, today).value
        writer.writerow(
            [
                loan.id,
                sanitize_csv_text(item.code),
                sanitize_csv_text(item.title),
                sanitize_csv_text(item.category),
                sanitize_csv_text(borrower.name),
                sanitize_csv_text(borrower.email),
                sanitize_csv_text(eff),
                loan.issued_at.isoformat() if loan.issued_at else "",
                loan.due_date.isoformat() if loan.due_date else "",
            ]
        )
    return buf.getvalue()
