from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260708_0026"
down_revision = "20260708_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists app_refresh_tokens (
            id uuid primary key,
            user_id uuid not null references app_users (id) on delete cascade,
            token_hash text not null unique,
            expires_at timestamptz not null,
            last_used_at timestamptz,
            revoked_at timestamptz,
            replaced_by_token_id uuid,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_app_refresh_tokens_user_id
            on app_refresh_tokens (user_id)
        """
    )
    op.execute(
        """
        create index if not exists idx_app_refresh_tokens_active
            on app_refresh_tokens (expires_at)
            where revoked_at is null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_app_refresh_tokens_active")
    op.execute("drop index if exists idx_app_refresh_tokens_user_id")
    op.execute("drop table if exists app_refresh_tokens")
