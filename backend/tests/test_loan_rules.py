from datetime import date

import pytest

from app.domain.loan_rules import (
    EffectiveLoanStatus,
    LoanAction,
    LoanStatus,
    allowed_actions,
    can_perform_action,
    compute_effective_status,
    validate_transition,
)
from app.errors import DomainError
from app.models import UserRole

BORROWER_ID = 10
LIBRARIAN_ID = 1
OTHER_MEMBER_ID = 20

EXPECTED_ALLOWED: dict[tuple[LoanStatus, str], set[LoanAction]] = {
    # Requested
    (LoanStatus.REQUESTED, "librarian"): {LoanAction.ISSUE, LoanAction.CANCEL},
    (LoanStatus.REQUESTED, "owner"): {LoanAction.CANCEL},
    (LoanStatus.REQUESTED, "other_member"): set(),
    # Issued
    (LoanStatus.ISSUED, "librarian"): {LoanAction.RETURN, LoanAction.MARK_LOST},
    (LoanStatus.ISSUED, "owner"): set(),
    (LoanStatus.ISSUED, "other_member"): set(),
    # Terminal states
    (LoanStatus.RETURNED, "librarian"): set(),
    (LoanStatus.RETURNED, "owner"): set(),
    (LoanStatus.RETURNED, "other_member"): set(),
    (LoanStatus.LOST, "librarian"): set(),
    (LoanStatus.LOST, "owner"): set(),
    (LoanStatus.LOST, "other_member"): set(),
    (LoanStatus.CANCELLED, "librarian"): set(),
    (LoanStatus.CANCELLED, "owner"): set(),
    (LoanStatus.CANCELLED, "other_member"): set(),
}

ACTOR_CASES: list[tuple[str, int, UserRole]] = [
    ("librarian", LIBRARIAN_ID, UserRole.LIBRARIAN),
    ("owner", BORROWER_ID, UserRole.MEMBER),
    ("other_member", OTHER_MEMBER_ID, UserRole.MEMBER),
]


@pytest.mark.parametrize("status", list(LoanStatus))
@pytest.mark.parametrize("action", list(LoanAction))
@pytest.mark.parametrize("actor_label,actor_id,actor_role", ACTOR_CASES)
def test_transition_matrix_exhaustive(
    status: LoanStatus,
    action: LoanAction,
    actor_label: str,
    actor_id: int,
    actor_role: UserRole,
) -> None:
    expected_ok = action in EXPECTED_ALLOWED[(status, actor_label)]
    assert (
        can_perform_action(
            status=status,
            borrower_id=BORROWER_ID,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
        )
        is expected_ok
    )

    if expected_ok:
        spec = validate_transition(
            status=status,
            borrower_id=BORROWER_ID,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
        )
        assert status in spec.from_statuses
    else:
        with pytest.raises(DomainError) as exc_info:
            validate_transition(
                status=status,
                borrower_id=BORROWER_ID,
                actor_id=actor_id,
                actor_role=actor_role,
                action=action,
            )
        if actor_label == "other_member" and action == LoanAction.CANCEL:
            assert exc_info.value.http_status == 404
        elif actor_role == UserRole.MEMBER and action != LoanAction.CANCEL:
            assert exc_info.value.http_status == 403
        else:
            assert exc_info.value.http_status == 409


@pytest.mark.parametrize("status", list(LoanStatus))
@pytest.mark.parametrize("actor_label,actor_id,actor_role", ACTOR_CASES)
def test_allowed_actions_matches_matrix(
    status: LoanStatus,
    actor_label: str,
    actor_id: int,
    actor_role: UserRole,
) -> None:
    actual = set(
        allowed_actions(
            status=status,
            borrower_id=BORROWER_ID,
            actor_id=actor_id,
            actor_role=actor_role,
        )
    )
    assert actual == EXPECTED_ALLOWED[(status, actor_label)]


def test_effective_status_due_today_is_not_overdue() -> None:
    today = date(2026, 6, 15)
    assert compute_effective_status(LoanStatus.ISSUED, date(2026, 6, 15), today) == (
        EffectiveLoanStatus.ISSUED
    )
    assert compute_effective_status(LoanStatus.ISSUED, date(2026, 6, 14), today) == (
        EffectiveLoanStatus.OVERDUE
    )
    assert compute_effective_status(LoanStatus.RETURNED, date(2026, 6, 10), today) == (
        EffectiveLoanStatus.RETURNED
    )
