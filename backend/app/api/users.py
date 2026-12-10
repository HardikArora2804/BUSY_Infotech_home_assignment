from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import require_librarian
from app.db import get_db
from app.models import User, UserRole
from app.schemas.auth import UserOut

router = APIRouter(tags=["users"])


@router.get("/api/users", response_model=list[UserOut])
def list_users_route(
    role: UserRole | None = None,
    _actor: User = Depends(require_librarian),
    db: Session = Depends(get_db, scope="function"),
) -> list[UserOut]:
    stmt = select(User).order_by(User.name.asc(), User.id.asc())
    if role is not None:
        stmt = stmt.where(User.role == role)
    users = db.scalars(stmt).all()
    return [UserOut.model_validate(user) for user in users]
