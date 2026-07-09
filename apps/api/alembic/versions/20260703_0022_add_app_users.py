from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260703_0022"
down_revision = "20260703_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists app_users (
            id uuid primary key,
            email text not null unique,
            password_hash text not null,
            display_name text,
            role text not null default 'admin',
            is_active boolean not null default true,
            last_login_at timestamptz,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        """
        create index if not exists idx_app_users_active_email
            on app_users (email)
            where is_active = true
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_app_users_active_email")
    op.execute("drop table if exists app_users")
