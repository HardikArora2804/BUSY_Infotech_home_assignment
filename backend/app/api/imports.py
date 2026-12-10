from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.auth.deps import require_librarian
from app.clock import Clock, get_clock
from app.db import get_db
from app.models import User
from app.schemas.imports import ItemImportReportOut
from app.services import imports as imports_service

router = APIRouter(tags=["items"])


@router.post("/api/items/import", response_model=ItemImportReportOut)
def import_items_route(
    file: UploadFile = File(...),
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> ItemImportReportOut:
    raw_bytes = file.file.read()
    return imports_service.import_items_csv(db, actor, clock.now(), raw_bytes=raw_bytes)
