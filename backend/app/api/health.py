from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db

router = APIRouter(tags=["ops"])


@router.get("/api/healthz")
def healthz(db: Session = Depends(get_db, scope="function")) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
