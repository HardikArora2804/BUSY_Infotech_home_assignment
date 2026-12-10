from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.auth.deps import current_user, require_librarian
from app.clock import Clock, get_clock, today_local
from app.config import get_settings
from app.db import get_db
from app.domain.loan_rules import EffectiveLoanStatus
from app.errors import DomainError
from app.models import User, UserRole
from app.schemas.loans import (
    AddNoteRequest,
    BulkReturnReportOut,
    BulkReturnRequest,
    CreateLoanRequest,
    IssueLoanRequest,
    LoanActionNoteRequest,
    LoanDetailOut,
    LoanListOut,
    LoanSortField,
    SortDir,
)
from app.services import loans as loans_service

router = APIRouter(tags=["loans"])


@router.get("/api/loans/export.csv")
def export_loans_csv_route(
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> Response:
    today = today_local(clock.now(), get_settings().tz)
    csv_text = loans_service.export_issued_loans_csv(db, actor, today)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="loans-out.csv"'},
    )


@router.post("/api/loans/bulk-return", response_model=BulkReturnReportOut)
def bulk_return_route(
    body: BulkReturnRequest,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> BulkReturnReportOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.bulk_return_loans(
        db,
        actor,
        now,
        today,
        loan_ids=body.loan_ids,
        note=body.note,
    )


@router.get("/api/loans", response_model=LoanListOut)
def list_loans_route(
    q: str | None = Query(default=None),
    status: EffectiveLoanStatus | None = Query(default=None),
    item_id: int | None = Query(default=None),
    borrower_id: int | None = Query(default=None),
    sort: LoanSortField = Query(default=LoanSortField.REQUESTED_AT),
    dir: SortDir = Query(default=SortDir.DESC),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanListOut:
    today = today_local(clock.now(), get_settings().tz)
    return loans_service.list_loans(
        db,
        actor,
        today,
        q=q,
        status=status,
        item_id=item_id,
        borrower_id=borrower_id,
        sort=sort,
        dir=dir,
        page=page,
        page_size=page_size,
    )


@router.post("/api/loans", response_model=LoanDetailOut, status_code=201)
def create_loan_route(
    body: CreateLoanRequest,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    if actor.role == UserRole.LIBRARIAN:
        if body.borrower_id is None or body.due_date is None:
            raise DomainError(
                "VALIDATION_ERROR",
                "Librarians must specify borrower_id and due_date to create a loan directly.",
                http_status=422,
            )
        return loans_service.create_direct_loan(
            db,
            actor,
            now,
            today,
            item_id=body.item_id,
            borrower_id=body.borrower_id,
            due_date=body.due_date,
            note=body.note,
        )
    return loans_service.request_loan(db, actor, now, today, item_id=body.item_id)


@router.get("/api/loans/{loan_id}", response_model=LoanDetailOut)
def get_loan_route(
    loan_id: int,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    today = today_local(clock.now(), get_settings().tz)
    return loans_service.get_loan_detail(db, actor, today, loan_id)


@router.post("/api/loans/{loan_id}/issue", response_model=LoanDetailOut)
def issue_loan_route(
    loan_id: int,
    body: IssueLoanRequest,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.issue_loan(
        db,
        actor,
        now,
        today,
        loan_id,
        due_date=body.due_date,
        note=body.note,
    )


@router.post("/api/loans/{loan_id}/return", response_model=LoanDetailOut)
def return_loan_route(
    loan_id: int,
    body: LoanActionNoteRequest | None = None,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.return_loan(
        db,
        actor,
        now,
        today,
        loan_id,
        note=body.note if body else None,
    )


@router.post("/api/loans/{loan_id}/lost", response_model=LoanDetailOut)
def mark_lost_route(
    loan_id: int,
    body: LoanActionNoteRequest | None = None,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.mark_loan_lost(
        db,
        actor,
        now,
        today,
        loan_id,
        note=body.note if body else None,
    )


@router.post("/api/loans/{loan_id}/cancel", response_model=LoanDetailOut)
def cancel_loan_route(
    loan_id: int,
    body: LoanActionNoteRequest | None = None,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.cancel_loan(
        db,
        actor,
        now,
        today,
        loan_id,
        note=body.note if body else None,
    )


@router.post("/api/loans/{loan_id}/notes", response_model=LoanDetailOut)
def add_note_route(
    loan_id: int,
    body: AddNoteRequest,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> LoanDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.add_loan_note(db, actor, now, today, loan_id, text=body.text)
