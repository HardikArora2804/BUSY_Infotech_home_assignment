from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth.deps import current_user, require_librarian
from app.auth.rate_limit import get_client_ip, login_rate_limiter
from app.auth.sessions import (
    SESSION_COOKIE_NAME,
    SESSION_TTL,
    authenticate_user,
    create_session,
    delete_session,
)
from app.clock import Clock, get_clock
from app.config import get_settings
from app.db import get_db
from app.errors import DomainError
from app.models import User
from app.schemas.auth import LoginRequest, UserOut

router = APIRouter(tags=["auth"])


@router.post("/api/auth/login", response_model=UserOut)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> UserOut:
    now = clock.now()
    ip = get_client_ip(request)
    login_rate_limiter.check(ip, body.email, now)
    try:
        user = authenticate_user(db, body.email, body.password)
        raw_token, _ = create_session(db, user.id, now)
        result = UserOut.model_validate(user)
    except DomainError:
        login_rate_limiter.record_failure(ip, body.email, now)
        raise

    login_rate_limiter.reset(ip, body.email)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        path="/",
        secure=get_settings().env == "prod",
        max_age=int(SESSION_TTL.total_seconds()),
    )
    return result


@router.post("/api/auth/logout")
def logout(
    response: Response,
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if session_id:
        delete_session(db, session_id)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/api/librarian-check")
def librarian_check(user: User = Depends(require_librarian)) -> dict[str, str | int]:
    return {"status": "ok", "user_id": user.id}
