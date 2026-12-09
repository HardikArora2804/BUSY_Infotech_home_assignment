from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.errors import DomainError
from app.models import UserRole


class LoanStatus(StrEnum):
    REQUESTED = "requested"
    ISSUED = "issued"
    RETURNED = "returned"
    LOST = "lost"
    CANCELLED = "cancelled"


class LoanAction(StrEnum):
    ISSUE = "issue"
    RETURN = "return"
    MARK_LOST = "mark_lost"
    CANCEL = "cancel"


class LoanEventType(StrEnum):
    REQUESTED = "requested"
    ISSUED = "issued"
    RETURNED = "returned"
    LOST = "lost"
    CANCELLED = "cancelled"
    FOUND = "found"
    NOTE = "note"


class EffectiveLoanStatus(StrEnum):
    REQUESTED = "requested"
    ISSUED = "issued"
    OVERDUE = "overdue"
    RETURNED = "returned"
    LOST = "lost"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class TransitionSpec:
    from_statuses: frozenset[LoanStatus]
    to_status: LoanStatus
    event_type: LoanEventType
    allowed_roles: frozenset[UserRole]
    allow_borrower_owner: bool = False


TRANSITIONS: dict[LoanAction, TransitionSpec] = {
    LoanAction.ISSUE: TransitionSpec(
        from_statuses=frozenset({LoanStatus.REQUESTED}),
        to_status=LoanStatus.ISSUED,
        event_type=LoanEventType.ISSUED,
        allowed_roles=frozenset({UserRole.LIBRARIAN}),
    ),
    LoanAction.RETURN: TransitionSpec(
        from_statuses=frozenset({LoanStatus.ISSUED}),
        to_status=LoanStatus.RETURNED,
        event_type=LoanEventType.RETURNED,
        allowed_roles=frozenset({UserRole.LIBRARIAN}),
    ),
    LoanAction.MARK_LOST: TransitionSpec(
        from_statuses=frozenset({LoanStatus.ISSUED}),
        to_status=LoanStatus.LOST,
        event_type=LoanEventType.LOST,
        allowed_roles=frozenset({UserRole.LIBRARIAN}),
    ),
    LoanAction.CANCEL: TransitionSpec(
        from_statuses=frozenset({LoanStatus.REQUESTED}),
        to_status=LoanStatus.CANCELLED,
        event_type=LoanEventType.CANCELLED,
        allowed_roles=frozenset({UserRole.LIBRARIAN, UserRole.MEMBER}),
        allow_borrower_owner=True,
    ),
}


def compute_effective_status(
    status: LoanStatus,
    due_date: date | None,
    today: date,
) -> EffectiveLoanStatus:
    """Overdue is derived whenever an issued loan is past its local due_date."""
    if status == LoanStatus.ISSUED and due_date is not None and due_date < today:
        return EffectiveLoanStatus.OVERDUE
    return EffectiveLoanStatus(status.value)


def can_perform_action(
    *,
    status: LoanStatus,
    borrower_id: int,
    actor_id: int,
    actor_role: UserRole,
    action: LoanAction,
) -> bool:
    spec = TRANSITIONS[action]
    if actor_role not in spec.allowed_roles:
        return False
    if actor_role == UserRole.MEMBER and (
        not spec.allow_borrower_owner or borrower_id != actor_id
    ):
        return False
    return status in spec.from_statuses


def allowed_actions(
    *,
    status: LoanStatus,
    borrower_id: int,
    actor_id: int,
    actor_role: UserRole,
) -> list[LoanAction]:
    return [
        action
        for action in LoanAction
        if can_perform_action(
            status=status,
            borrower_id=borrower_id,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
        )
    ]


def validate_transition(
    *,
    status: LoanStatus,
    borrower_id: int,
    actor_id: int,
    actor_role: UserRole,
    action: LoanAction,
) -> TransitionSpec:
    spec = TRANSITIONS[action]
    if actor_role not in spec.allowed_roles:
        raise DomainError(
            "FORBIDDEN",
            f"Only librarians can {action.value.replace('_', ' ')} a loan.",
            http_status=403,
        )
    if actor_role == UserRole.MEMBER and (
        not spec.allow_borrower_owner or borrower_id != actor_id
    ):
        raise DomainError(
            "LOAN_NOT_FOUND",
            "Loan not found.",
            http_status=404,
        )
    if status not in spec.from_statuses:
        required = ", ".join(s.value for s in sorted(spec.from_statuses, key=lambda x: x.value))
        raise DomainError(
            "INVALID_LOAN_TRANSITION",
            f"Cannot {action.value.replace('_', ' ')} a loan in '{status.value}' status "
            f"(required: {required}).",
            http_status=409,
        )
    return spec
