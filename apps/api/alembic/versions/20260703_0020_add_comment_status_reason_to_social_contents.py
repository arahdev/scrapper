from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260703_0020"
down_revision = "20260703_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            add column if not exists comment_status_reason text null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_contents
            drop column if exists comment_status_reason
        """
    )
