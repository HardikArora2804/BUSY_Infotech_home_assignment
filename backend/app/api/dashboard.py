from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.clock import Clock, get_clock, today_local
from app.config import get_settings
from app.db import get_db
from app.models import User
from app.schemas.dashboard import DashboardOut
from app.services import dashboard as dashboard_service

router = APIRouter(tags=["dashboard"])


@router.get("/api/dashboard", response_model=DashboardOut)
def get_dashboard_route(
    actor: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> DashboardOut:
    now = clock.now()
    tz = get_settings().tz
    today = today_local(now, tz)
    return dashboard_service.get_dashboard(db, actor, now, today, tz)
