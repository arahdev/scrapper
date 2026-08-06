from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0061"
down_revision = "20260728_0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            add column if not exists rejection_reason text null
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_issue_cluster_snapshots
            drop column if exists rejection_reason
        """
    )
