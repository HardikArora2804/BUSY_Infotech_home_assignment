from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import CITEXT, ENUM
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UserRole(StrEnum):
    LIBRARIAN = "librarian"
    MEMBER = "member"


class AvailabilityStatus(StrEnum):
    AVAILABLE = "available"
    REQUESTED = "requested"
    OUT = "out"
    OVERDUE = "overdue"
    MISSING = "missing"


user_role_enum = ENUM(
    UserRole,
    name="user_role",
    values_callable=lambda enum_cls: [item.value for item in enum_cls],
    create_type=False,
)

loan_status_enum = ENUM(
    "requested",
    "issued",
    "returned",
    "lost",
    "cancelled",
    name="loan_status",
    create_type=False,
)

loan_event_type_enum = ENUM(
    "requested",
    "issued",
    "returned",
    "lost",
    "cancelled",
    "found",
    "note",
    name="loan_event_type",
    create_type=False,
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(CITEXT, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[UserRole] = mapped_column(user_role_enum, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index("ix_sessions_user_id", "user_id"),
        Index("ix_sessions_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("length(btrim(code)) > 0", name="items_code_nonempty"),
        CheckConstraint("length(btrim(title)) > 0", name="items_title_nonempty"),
        CheckConstraint("length(btrim(category)) > 0", name="items_category_nonempty"),
        Index("ix_items_category", "category"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ItemCustodian(Base):
    __tablename__ = "item_custodians"
    __table_args__ = (Index("ix_item_custodians_librarian_id", "librarian_id"),)

    item_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("items.id", ondelete="CASCADE"),
        primary_key=True,
    )
    librarian_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        primary_key=True,
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('requested', 'cancelled') "
            "OR (issued_at IS NOT NULL AND due_date IS NOT NULL)",
            name="issued_fields",
        ),
        CheckConstraint(
            "status IN ('requested', 'issued') OR closed_at IS NOT NULL",
            name="closed_fields",
        ),
        Index(
            "one_open_loan_per_item",
            "item_id",
            unique=True,
            postgresql_where=text("status IN ('requested', 'issued')"),
        ),
        Index("ix_loans_borrower_id", "borrower_id"),
        Index("ix_loans_status_due_date", "status", "due_date"),
        Index("ix_loans_requested_at", "requested_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("items.id"), nullable=False)
    borrower_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(loan_status_enum, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoanEvent(Base):
    __tablename__ = "loan_events"
    __table_args__ = (Index("ix_loan_events_loan_id_occurred_at", "loan_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    loan_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("loans.id"), nullable=False)
    type: Mapped[str] = mapped_column(loan_event_type_enum, nullable=False)
    actor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AlertDismissal(Base):
    __tablename__ = "alert_dismissals"

    loan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("loans.id"),
        primary_key=True,
    )
    dismissed_by: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id"),
        nullable=False,
    )
    dismissed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
