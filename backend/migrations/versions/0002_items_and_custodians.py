"""items with archive and missing markers; item custodians

Revision ID: 0002_items_custodians
Revises: 0001_users_sessions
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_items_custodians"
down_revision: str | Sequence[str] | None = "0001_users_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE items (
            id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            code          TEXT NOT NULL UNIQUE,
            title         TEXT NOT NULL,
            category      TEXT NOT NULL,
            archived_at   TIMESTAMPTZ,
            missing_since TIMESTAMPTZ,
            created_at    TIMESTAMPTZ NOT NULL,
            updated_at    TIMESTAMPTZ NOT NULL,
            CONSTRAINT items_code_nonempty CHECK (length(btrim(code)) > 0),
            CONSTRAINT items_title_nonempty CHECK (length(btrim(title)) > 0),
            CONSTRAINT items_category_nonempty CHECK (length(btrim(category)) > 0)
        )
        """
    )
    op.execute("CREATE INDEX items_title_trgm ON items USING gin (title gin_trgm_ops)")
    op.execute("CREATE INDEX ix_items_category ON items (category)")

    op.execute(
        """
        CREATE TABLE item_custodians (
            item_id      BIGINT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            librarian_id BIGINT NOT NULL REFERENCES users(id),
            assigned_at  TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (item_id, librarian_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_item_custodians_librarian_id ON item_custodians (librarian_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS item_custodians")
    op.execute("DROP TABLE IF EXISTS items")
