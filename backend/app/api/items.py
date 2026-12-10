from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import current_user, require_librarian
from app.clock import Clock, get_clock, today_local
from app.config import get_settings
from app.db import get_db
from app.models import AvailabilityStatus, User
from app.schemas.items import (
    ItemCreate,
    ItemDetailOut,
    ItemListOut,
    ItemSummaryOut,
    ItemUpdate,
    SetCustodiansRequest,
)
from app.schemas.loans import LoanActionNoteRequest
from app.services import items as items_service
from app.services import loans as loans_service

router = APIRouter(tags=["items"])


@router.get("/api/items", response_model=ItemListOut)
def list_items_route(
    q: str | None = None,
    category: str | None = None,
    availability: AvailabilityStatus | None = None,
    include_archived: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemListOut:
    today = today_local(clock.now(), get_settings().tz)
    return items_service.list_items(
        db,
        actor,
        today,
        q=q,
        category=category,
        availability=availability,
        include_archived=include_archived,
        page=page,
        page_size=page_size,
    )


@router.post("/api/items", response_model=ItemSummaryOut, status_code=201)
def create_item_route(
    body: ItemCreate,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemSummaryOut:
    return items_service.create_item(
        db,
        actor,
        clock.now(),
        code=body.code,
        title=body.title,
        category=body.category,
    )


@router.get("/api/items/{item_id}", response_model=ItemDetailOut)
def get_item_route(
    item_id: int,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    today = today_local(clock.now(), get_settings().tz)
    return items_service.get_item(db, actor, today, item_id)


@router.patch("/api/items/{item_id}", response_model=ItemDetailOut)
def update_item_route(
    item_id: int,
    body: ItemUpdate,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return items_service.update_item(
        db,
        actor,
        now,
        today,
        item_id,
        code=body.code,
        title=body.title,
        category=body.category,
    )


@router.post("/api/items/{item_id}/archive", response_model=ItemDetailOut)
def archive_item_route(
    item_id: int,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return items_service.archive_item(db, actor, now, today, item_id)


@router.post("/api/items/{item_id}/restore", response_model=ItemDetailOut)
def restore_item_route(
    item_id: int,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return items_service.restore_item(db, actor, now, today, item_id)


@router.post("/api/items/{item_id}/found", response_model=ItemDetailOut)
def mark_item_found_route(
    item_id: int,
    body: LoanActionNoteRequest | None = None,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return loans_service.mark_item_found(
        db,
        actor,
        now,
        today,
        item_id,
        note=body.note if body else None,
    )


@router.put("/api/items/{item_id}/custodians", response_model=ItemDetailOut)
def set_custodians_route(
    item_id: int,
    body: SetCustodiansRequest,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemDetailOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return items_service.set_item_custodians(
        db,
        actor,
        now,
        today,
        item_id,
        body.librarian_ids,
    )


@router.get("/api/me/custodian-items", response_model=ItemListOut)
def my_custodian_items_route(
    include_archived: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemListOut:
    today = today_local(clock.now(), get_settings().tz)
    return items_service.list_items(
        db,
        actor,
        today,
        include_archived=include_archived,
        librarian_id=actor.id,
        page=page,
        page_size=page_size,
    )
