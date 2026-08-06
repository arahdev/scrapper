from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260728_0058"
down_revision = "20260728_0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add column if not exists cluster_retry_count integer not null default 0
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add constraint social_content_issue_assignments_cluster_retry_count_check
            check (cluster_retry_count >= 0)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop constraint if exists social_content_issue_assignments_cluster_retry_count_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop column if exists cluster_retry_count
        """
    )
