from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260809_0066"
down_revision = "20260807_0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists app_users
            alter column password_hash drop not null,
            add column if not exists google_sub text null,
            add column if not exists picture_url text null
        """
    )
    op.execute(
        """
        create unique index if not exists idx_app_users_google_sub
            on app_users (google_sub)
            where google_sub is not null
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_app_users_google_sub")
    op.execute(
        """
        alter table if exists app_users
            drop column if exists picture_url,
            drop column if exists google_sub
        """
    )
    op.execute(
        """
        update app_users
        set password_hash = ''
        where password_hash is null
        """
    )
    op.execute(
        """
        alter table if exists app_users
            alter column password_hash set not null
        """
    )
