"""users and sessions tables

Revision ID: 0001_users_sessions
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_users_sessions"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE TYPE user_role AS ENUM ('librarian', 'member')")

    op.execute(
        """
        CREATE TABLE users (
            id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            email         CITEXT NOT NULL UNIQUE,
            name          TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role          user_role NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX users_name_trgm ON users USING gin (name gin_trgm_ops)")
    op.execute("CREATE INDEX users_email_trgm ON users USING gin ((email::text) gin_trgm_ops)")

    op.execute(
        """
        CREATE TABLE sessions (
            id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            token_hash TEXT NOT NULL UNIQUE,
            user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX ix_sessions_user_id ON sessions (user_id)")
    op.execute("CREATE INDEX ix_sessions_expires_at ON sessions (expires_at)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS sessions")
    op.execute("DROP TABLE IF EXISTS users")
    op.execute("DROP TYPE IF EXISTS user_role")
