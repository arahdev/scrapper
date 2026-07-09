from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260702_0011"
down_revision = "20260702_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            add column if not exists last_crawled_at timestamptz null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_target_accounts
            drop column if exists last_crawled_at
        """
    )
