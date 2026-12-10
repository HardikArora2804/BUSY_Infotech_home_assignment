from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require_librarian
from app.clock import Clock, get_clock, today_local
from app.config import get_settings
from app.db import get_db
from app.models import User
from app.schemas.alerts import AlertCountOut, AlertListOut, DismissAlertOut
from app.services import alerts as alerts_service

router = APIRouter(tags=["alerts"])


@router.get("/api/alerts", response_model=AlertListOut)
def list_alerts_route(
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> AlertListOut:
    today = today_local(clock.now(), get_settings().tz)
    return alerts_service.list_overdue_alerts(db, actor, today)


@router.get("/api/alerts/count", response_model=AlertCountOut)
def alert_count_route(
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> AlertCountOut:
    today = today_local(clock.now(), get_settings().tz)
    return alerts_service.get_alert_count(db, actor, today)


@router.post("/api/alerts/{loan_id}/dismiss", response_model=DismissAlertOut)
def dismiss_alert_route(
    loan_id: int,
    actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> DismissAlertOut:
    now = clock.now()
    today = today_local(now, get_settings().tz)
    return alerts_service.dismiss_alert(db, actor, now, today, loan_id)
