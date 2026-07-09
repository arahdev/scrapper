from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260703_0023"
down_revision = "20260703_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_comments
            drop column if exists raw_data
        """
    )
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists raw_data
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists raw_data jsonb
        """
    )
    op.execute(
        """
        alter table if exists social_comments
            add column if not exists raw_data jsonb
        """
    )
