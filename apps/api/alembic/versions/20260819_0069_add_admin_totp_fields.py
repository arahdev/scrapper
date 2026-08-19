from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260819_0069"
down_revision = "20260815_0068"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists app_users
            add column if not exists totp_enabled boolean not null default false,
            add column if not exists totp_secret text null,
            add column if not exists totp_verified_at timestamptz null
        """
    )
    op.execute(
        """
        alter table if exists app_refresh_tokens
            add column if not exists totp_verified boolean not null default false
        """
    )
    op.execute(
        """
        create index if not exists idx_app_users_totp_enabled
            on app_users (totp_enabled)
            where totp_enabled = true
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_app_users_totp_enabled")
    op.execute(
        """
        alter table if exists app_refresh_tokens
            drop column if exists totp_verified
        """
    )
    op.execute(
        """
        alter table if exists app_users
            drop column if exists totp_verified_at,
            drop column if exists totp_secret,
            drop column if exists totp_enabled
        """
    )
