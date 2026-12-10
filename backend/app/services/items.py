from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, case, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.domain.loan_rules import LoanStatus, compute_effective_status
from app.errors import DomainError
from app.models import AvailabilityStatus, Item, ItemCustodian, Loan, User, UserRole
from app.schemas.items import (
    CustodianOut,
    ItemDetailOut,
    ItemListOut,
    ItemLoanOut,
    ItemSummaryOut,
)
from app.services.sql_utils import escape_like

OPEN_LOAN_STATUSES = (LoanStatus.REQUESTED.value, LoanStatus.ISSUED.value)


def availability_expr(open_loan: type[Loan], today: date) -> ColumnElement[str]:
    """Compute item availability from missing_since and the joined open loan."""
    return case(
        (Item.missing_since.is_not(None), AvailabilityStatus.MISSING.value),
        (open_loan.status == LoanStatus.REQUESTED.value, AvailabilityStatus.REQUESTED.value),
        (
            and_(open_loan.status == LoanStatus.ISSUED.value, open_loan.due_date < today),
            AvailabilityStatus.OVERDUE.value,
        ),
        (open_loan.status == LoanStatus.ISSUED.value, AvailabilityStatus.OUT.value),
        else_=AvailabilityStatus.AVAILABLE.value,
    )


def _open_loan_join(open_loan: type[Loan]) -> ColumnElement[bool]:
    return and_(open_loan.item_id == Item.id, open_loan.status.in_(OPEN_LOAN_STATUSES))


def _load_custodians_map(db: Session, item_ids: list[int]) -> dict[int, list[CustodianOut]]:
    if not item_ids:
        return {}
    rows = db.execute(
        select(ItemCustodian.item_id, User)
        .join(User, User.id == ItemCustodian.librarian_id)
        .where(ItemCustodian.item_id.in_(item_ids))
        .order_by(User.name.asc(), User.id.asc())
    ).all()
    grouped: dict[int, list[CustodianOut]] = defaultdict(list)
    for item_id, user in rows:
        grouped[item_id].append(CustodianOut.model_validate(user))
    return grouped


def _to_item_out(
    item: Item,
    availability: str,
    custodians: list[CustodianOut],
) -> ItemSummaryOut:
    return ItemSummaryOut(
        id=item.id,
        code=item.code,
        title=item.title,
        category=item.category,
        availability=AvailabilityStatus(availability),
        archived_at=item.archived_at,
        missing_since=item.missing_since,
        created_at=item.created_at,
        updated_at=item.updated_at,
        custodians=custodians,
    )


def _get_item_for_librarian(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)
    return item


def _raise_if_duplicate_code(exc: IntegrityError, code: str) -> None:
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if constraint == "items_code_key" or "items_code_key" in str(exc.orig):
        raise DomainError(
            "ITEM_CODE_EXISTS",
            f"An item with code '{code}' already exists.",
            http_status=409,
        ) from exc
    raise exc


def list_items(
    db: Session,
    actor: User,
    today: date,
    *,
    q: str | None = None,
    category: str | None = None,
    availability: AvailabilityStatus | None = None,
    include_archived: bool = False,
    librarian_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> ItemListOut:
    open_loan = aliased(Loan)
    avail_col = availability_expr(open_loan, today)
    filters: list[ColumnElement[bool]] = []

    if actor.role != UserRole.LIBRARIAN or not include_archived:
        filters.append(Item.archived_at.is_(None))
    if librarian_id is not None:
        filters.append(
            Item.id.in_(
                select(ItemCustodian.item_id).where(ItemCustodian.librarian_id == librarian_id)
            )
        )
    if q and q.strip():
        pattern = f"%{escape_like(q.strip())}%"
        filters.append(
            or_(
                Item.title.ilike(pattern, escape="\\"),
                Item.code.ilike(pattern, escape="\\"),
            )
        )
    if category and category.strip():
        filters.append(Item.category == category.strip())
    if availability is not None:
        filters.append(avail_col == availability.value)

    total = (
        db.scalar(
            select(func.count())
            .select_from(Item)
            .outerjoin(open_loan, _open_loan_join(open_loan))
            .where(*filters)
        )
        or 0
    )
    rows = db.execute(
        select(Item, avail_col.label("availability"))
        .outerjoin(open_loan, _open_loan_join(open_loan))
        .where(*filters)
        .order_by(Item.title.asc(), Item.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    custodians_map = _load_custodians_map(db, [item.id for item, _ in rows])
    return ItemListOut(
        rows=[
            _to_item_out(item, avail, custodians_map.get(item.id, []))
            for item, avail in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_item(db: Session, actor: User, today: date, item_id: int) -> ItemDetailOut:
    open_loan = aliased(Loan)
    avail_col = availability_expr(open_loan, today).label("availability")
    row = db.execute(
        select(Item, avail_col)
        .outerjoin(open_loan, _open_loan_join(open_loan))
        .where(Item.id == item_id)
    ).first()
    if row is None:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)
    item, avail = row
    if item.archived_at is not None and actor.role != UserRole.LIBRARIAN:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)

    custodians_map = _load_custodians_map(db, [item.id])

    loan_stmt = (
        select(Loan, User)
        .join(User, User.id == Loan.borrower_id)
        .where(Loan.item_id == item.id)
        .order_by(Loan.requested_at.desc(), Loan.id.desc())
    )
    if actor.role != UserRole.LIBRARIAN:
        loan_stmt = loan_stmt.where(Loan.borrower_id == actor.id)

    loan_rows = db.execute(loan_stmt).all()
    loans = [
        ItemLoanOut(
            id=loan.id,
            borrower=CustodianOut.model_validate(borrower),
            status=LoanStatus(loan.status),
            effective_status=compute_effective_status(
                LoanStatus(loan.status), loan.due_date, today
            ),
            requested_at=loan.requested_at,
            issued_at=loan.issued_at,
            due_date=loan.due_date,
            closed_at=loan.closed_at,
        )
        for loan, borrower in loan_rows
    ]

    summary = _to_item_out(item, avail, custodians_map.get(item.id, []))
    return ItemDetailOut(**summary.model_dump(), loans=loans)


def create_item(
    db: Session,
    actor: User,
    now: datetime,
    *,
    code: str,
    title: str,
    category: str,
) -> ItemSummaryOut:
    _ = actor
    item = Item(
        code=code,
        title=title,
        category=category,
        created_at=now,
        updated_at=now,
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
    except IntegrityError as exc:
        _raise_if_duplicate_code(exc, code)
    return _to_item_out(item, AvailabilityStatus.AVAILABLE.value, [])


def update_item(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    item_id: int,
    *,
    code: str | None = None,
    title: str | None = None,
    category: str | None = None,
) -> ItemDetailOut:
    item = _get_item_for_librarian(db, item_id)
    target_code = code if code is not None else item.code
    try:
        with db.begin_nested():
            if code is not None:
                item.code = code
            if title is not None:
                item.title = title
            if category is not None:
                item.category = category
            item.updated_at = now
            db.flush()
    except IntegrityError as exc:
        _raise_if_duplicate_code(exc, target_code)

    return get_item(db, actor, today, item.id)


def archive_item(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    item_id: int,
) -> ItemDetailOut:
    item = db.scalar(select(Item).where(Item.id == item_id).with_for_update())
    if item is None:
        raise DomainError("ITEM_NOT_FOUND", "Item not found.", http_status=404)
    if item.archived_at is not None:
        raise DomainError(
            "ITEM_ALREADY_ARCHIVED",
            f"Item {item.code} is already archived.",
            http_status=409,
        )
    has_open = db.scalar(
        select(Loan.id).where(Loan.item_id == item.id, Loan.status.in_(OPEN_LOAN_STATUSES))
    )
    if has_open is not None:
        raise DomainError(
            "ITEM_HAS_OPEN_LOAN",
            f"Cannot archive item {item.code} while it has an open loan.",
            http_status=409,
        )
    item.archived_at = now
    item.updated_at = now
    db.flush()
    return get_item(db, actor, today, item.id)


def restore_item(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    item_id: int,
) -> ItemDetailOut:
    item = _get_item_for_librarian(db, item_id)
    if item.archived_at is None:
        raise DomainError(
            "ITEM_NOT_ARCHIVED",
            f"Item {item.code} is not archived.",
            http_status=409,
        )
    item.archived_at = None
    item.updated_at = now
    db.flush()
    return get_item(db, actor, today, item.id)


def set_item_custodians(
    db: Session,
    actor: User,
    now: datetime,
    today: date,
    item_id: int,
    librarian_ids: list[int],
) -> ItemDetailOut:
    item = _get_item_for_librarian(db, item_id)
    unique_ids = list(dict.fromkeys(librarian_ids))
    if unique_ids:
        users = db.scalars(select(User).where(User.id.in_(unique_ids))).all()
        if len(users) != len(unique_ids) or any(u.role != UserRole.LIBRARIAN for u in users):
            raise DomainError(
                "INVALID_CUSTODIAN",
                "All custodians must be existing librarian accounts.",
                http_status=422,
            )

    db.execute(delete(ItemCustodian).where(ItemCustodian.item_id == item.id))
    for uid in unique_ids:
        db.add(ItemCustodian(item_id=item.id, librarian_id=uid, assigned_at=now))
    item.updated_at = now
    db.flush()
    return get_item(db, actor, today, item.id)
