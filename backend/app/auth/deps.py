from fastapi import Cookie, Depends
from sqlalchemy.orm import Session

from app.auth.sessions import SESSION_COOKIE_NAME, get_user_by_session_token
from app.clock import Clock, get_clock
from app.db import get_db
from app.errors import DomainError
from app.models import User, UserRole


def current_user(
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db, scope="function"),
    clock: Clock = Depends(get_clock),
) -> User:
    if not session_id:
        raise DomainError("NOT_AUTHENTICATED", "Authentication required", http_status=401)
    user = get_user_by_session_token(db, session_id, clock.now())
    if user is None:
        raise DomainError("NOT_AUTHENTICATED", "Authentication required", http_status=401)
    return user


def require_librarian(user: User = Depends(current_user)) -> User:
    if user.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can perform this action", http_status=403)
    return user
