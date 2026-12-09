from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import current_user, require_librarian
from app.clock import Clock, get_clock
from app.db import get_db
from app.models import AvailabilityStatus, User
from app.schemas.items import (
    ItemCreate,
    ItemListOut,
    ItemSummaryOut,
    ItemUpdate,
    SetCustodiansRequest,
)
from app.services import items as items_service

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
    db: Session = Depends(get_db),
) -> ItemListOut:
    return items_service.list_items(
        db,
        actor,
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
    db: Session = Depends(get_db),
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


@router.get("/api/items/{item_id}", response_model=ItemSummaryOut)
def get_item_route(
    item_id: int,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ItemSummaryOut:
    return items_service.get_item(db, actor, item_id)


@router.patch("/api/items/{item_id}", response_model=ItemSummaryOut)
def update_item_route(
    item_id: int,
    body: ItemUpdate,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ItemSummaryOut:
    return items_service.update_item(
        db,
        actor,
        clock.now(),
        item_id,
        code=body.code,
        title=body.title,
        category=body.category,
    )


@router.post("/api/items/{item_id}/archive", response_model=ItemSummaryOut)
def archive_item_route(
    item_id: int,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ItemSummaryOut:
    return items_service.archive_item(db, actor, clock.now(), item_id)


@router.post("/api/items/{item_id}/restore", response_model=ItemSummaryOut)
def restore_item_route(
    item_id: int,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ItemSummaryOut:
    return items_service.restore_item(db, actor, clock.now(), item_id)


@router.put("/api/items/{item_id}/custodians", response_model=ItemSummaryOut)
def set_custodians_route(
    item_id: int,
    body: SetCustodiansRequest,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> ItemSummaryOut:
    return items_service.set_item_custodians(
        db,
        actor,
        clock.now(),
        item_id,
        body.librarian_ids,
    )


@router.get("/api/me/custodian-items", response_model=ItemListOut)
def my_custodian_items_route(
    include_archived: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db),
) -> ItemListOut:
    return items_service.list_items(
        db,
        actor,
        include_archived=include_archived,
        librarian_id=actor.id,
        page=page,
        page_size=page_size,
    )
