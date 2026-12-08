import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.passwords import verify_dummy_password, verify_password
from app.errors import DomainError
from app.models import User, UserSession

SESSION_COOKIE_NAME = "session_id"
SESSION_TTL = timedelta(days=7)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def authenticate_user(db: Session, email: str, password: str) -> User:
    normalized = email.strip()
    user = db.scalar(select(User).where(User.email == normalized))
    if user is None:
        verify_dummy_password(password)
        raise DomainError("INVALID_CREDENTIALS", "Invalid email or password", http_status=401)
    if not verify_password(password, user.password_hash):
        raise DomainError("INVALID_CREDENTIALS", "Invalid email or password", http_status=401)
    return user


def create_session(db: Session, user_id: int, now: datetime) -> tuple[str, UserSession]:
    raw_token = secrets.token_urlsafe(32)
    session_row = UserSession(
        token_hash=hash_session_token(raw_token),
        user_id=user_id,
        created_at=now,
        expires_at=now + SESSION_TTL,
    )
    db.add(session_row)
    db.flush()
    return raw_token, session_row


def get_user_by_session_token(db: Session, raw_token: str, now: datetime) -> User | None:
    token_hash = hash_session_token(raw_token)
    stmt = (
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == token_hash, UserSession.expires_at > now)
    )
    return db.scalar(stmt)


def delete_session(db: Session, raw_token: str) -> None:
    token_hash = hash_session_token(raw_token)
    db.execute(delete(UserSession).where(UserSession.token_hash == token_hash))
