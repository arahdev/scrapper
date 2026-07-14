from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260714_0034"
down_revision = "20260714_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists comments_enabled boolean
        """
    )
    op.execute(
        """
        update social_target_accounts
        set comments_enabled = true
        where comments_enabled is null
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            alter column comments_enabled set default true
        """
    )
    op.execute(
        """
        alter table if exists social_target_accounts
            alter column comments_enabled set not null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists comments_enabled
        """
    )
