from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0010"
down_revision = "20260701_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists is_active boolean not null default true
        """
    )
    op.execute(
        """
        update social_target_accounts
        set is_active = true
        where is_active is distinct from true
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists is_active
        """
    )
