from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "20260723_0051"
down_revision = "20260723_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add column if not exists cluster_probability numeric(7, 6) null,
            add column if not exists cluster_outlier_score double precision null
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            add constraint social_content_issue_assignments_cluster_probability_check
            check (cluster_probability is null or cluster_probability between 0 and 1)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop constraint if exists social_content_issue_assignments_cluster_probability_check
        """
    )
    op.execute(
        """
        alter table if exists social_content_issue_assignments
            drop column if exists cluster_outlier_score,
            drop column if exists cluster_probability
        """
    )
