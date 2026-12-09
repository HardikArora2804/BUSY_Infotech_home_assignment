"""loans with one-open-loan-per-item index; append-only loan_events

Revision ID: 0003_loans_events
Revises: 0002_items_custodians
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_loans_events"
down_revision: str | Sequence[str] | None = "0002_items_custodians"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE loan_status AS ENUM ('requested', 'issued', 'returned', 'lost', 'cancelled')"
    )
    op.execute(
        "CREATE TYPE loan_event_type AS ENUM "
        "('requested', 'issued', 'returned', 'lost', 'cancelled', 'found', 'note')"
    )

    op.execute(
        """
        CREATE TABLE loans (
            id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            item_id      BIGINT NOT NULL REFERENCES items(id),
            borrower_id  BIGINT NOT NULL REFERENCES users(id),
            status       loan_status NOT NULL,
            requested_at TIMESTAMPTZ NOT NULL,
            issued_at    TIMESTAMPTZ,
            due_date     DATE,
            closed_at    TIMESTAMPTZ,
            CONSTRAINT issued_fields CHECK (
                status IN ('requested', 'cancelled')
                OR (issued_at IS NOT NULL AND due_date IS NOT NULL)
            ),
            CONSTRAINT closed_fields CHECK (
                status IN ('requested', 'issued')
                OR closed_at IS NOT NULL
            )
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX one_open_loan_per_item "
        "ON loans (item_id) WHERE status IN ('requested', 'issued')"
    )
    op.execute("CREATE INDEX ix_loans_borrower_id ON loans (borrower_id)")
    op.execute("CREATE INDEX ix_loans_status_due_date ON loans (status, due_date)")
    op.execute("CREATE INDEX ix_loans_requested_at ON loans (requested_at)")

    op.execute(
        """
        CREATE TABLE loan_events (
            id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            loan_id     BIGINT NOT NULL REFERENCES loans(id),
            type        loan_event_type NOT NULL,
            actor_id    BIGINT NOT NULL REFERENCES users(id),
            note        TEXT,
            occurred_at TIMESTAMPTZ NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_loan_events_loan_id_occurred_at ON loan_events (loan_id, occurred_at)"
    )

    op.execute(
        """
        CREATE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP;
        END
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER loan_events_no_update_delete
            BEFORE UPDATE OR DELETE ON loan_events
            FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER loan_events_no_truncate
            BEFORE TRUNCATE ON loan_events
            FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS loan_events_no_truncate ON loan_events")
    op.execute("DROP TRIGGER IF EXISTS loan_events_no_update_delete ON loan_events")
    op.execute("DROP FUNCTION IF EXISTS forbid_mutation()")
    op.execute("DROP TABLE IF EXISTS loan_events")
    op.execute("DROP TABLE IF EXISTS loans")
    op.execute("DROP TYPE IF EXISTS loan_event_type")
    op.execute("DROP TYPE IF EXISTS loan_status")
