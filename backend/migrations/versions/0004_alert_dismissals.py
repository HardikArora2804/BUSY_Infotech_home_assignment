"""overdue alert dismissals table keyed by loan_id

Revision ID: 0004_alert_dismissals
Revises: 0003_loans_events
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_alert_dismissals"
down_revision: str | Sequence[str] | None = "0003_loans_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE alert_dismissals (
            loan_id      BIGINT PRIMARY KEY REFERENCES loans(id),
            dismissed_by BIGINT NOT NULL REFERENCES users(id),
            dismissed_at TIMESTAMPTZ NOT NULL
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE alert_dismissals;")
