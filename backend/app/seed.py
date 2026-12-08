from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.clock import SystemClock
from app.db import get_engine
from app.models import User, UserRole

DEMO_USERS: tuple[tuple[str, str, UserRole, str], ...] = (
    ("kiran.deshmukh@example.com", "Kiran Deshmukh", UserRole.LIBRARIAN, "shelf-check-84"),
    ("sneha.pillai@example.com", "Sneha Pillai", UserRole.MEMBER, "studio-loan-29"),
)


def seed_v1(db: Session, now: datetime) -> list[User]:
    """Ensure baseline demo librarian and member accounts exist idempotently."""
    created_or_existing: list[User] = []
    for email, name, role, password in DEMO_USERS:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            created_or_existing.append(existing)
            continue
        user = User(
            email=email,
            name=name,
            password_hash=hash_password(password),
            role=role,
            created_at=now,
        )
        db.add(user)
        db.flush()
        created_or_existing.append(user)
    return created_or_existing


def main() -> None:
    now = SystemClock().now()
    engine = get_engine()
    with Session(bind=engine, autocommit=False, autoflush=False) as db, db.begin():
        users = seed_v1(db, now)
        print(f"Seeded/verified {len(users)} demo users.")


if __name__ == "__main__":
    main()
